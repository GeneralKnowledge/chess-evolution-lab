"""Arm S of the diagnostic training experiment (ideas/EXPERIMENT.md): SPSA on SF18 search margins.

The engine is the patched SF18 with the margins exposed as UCI options (TUNE build, defaults =
SF18, same bench). The objective is a hit rate over library records at D1's own node budget,
fresh hash per position:

  target items  train-split labels with lesson search_selection / search_budget: hit = D1 plays
                label.best_move
  control items train-split our_turn records where D1's move held up (lesson none or confidence R):
                hit = D1 plays the move it played in the game

J = mean hit over both sets together. The control set stops the tuner from simply making D1
change its mind everywhere. Node budgets stay fixed, so a gain cannot come from searching more.
The held-out split is never read here except by `score` when asked for it.
"""

from __future__ import annotations

import json
import math
import os
import random
from concurrent.futures import ProcessPoolExecutor

import chess
import chess.engine

PARAMS = {"razorA": 485, "razorB": 281, "futBase": 76, "futTtMiss": 23, "nmpDepth": 18, "nmpBase": 350,
          "lmrBase": 714, "capFutA": 232, "capFutB": 217, "capSee": 166, "qFutA": 42, "qFutB": 127,
          "singA": 53, "singB": 75, "qsFut": 351}
SEARCH_LESSONS = ("search_selection", "search_budget")


def budget(rec: dict) -> int:
    import re
    m = re.search(r"n(\d+)$", rec["provenance"].get("our_engine", ""))
    return int(m.group(1)) if m else 2048


def items(recs: list[dict], split: str) -> list[dict]:
    """-> [{fen, move, nodes, kind}] for the objective."""
    out = []
    for r in recs:
        if r.get("split") != split or r["kind"] != "our_turn":
            continue
        lab = r.get("label")
        if lab and lab["lesson"] in SEARCH_LESSONS:
            out.append({"fen": r["position"]["fen"], "move": lab["best_move"], "nodes": budget(r), "kind": "target",
                        "lesson": lab["lesson"]})
        elif not lab and (r["confidence"] == "R" or (r.get("d1") or {}).get("lesson") == "none") and r["moves"].get("ours"):
            out.append({"fen": r["position"]["fen"], "move": r["moves"]["ours"], "nodes": budget(r), "kind": "control",
                        "lesson": "none"})
    return out


def tier_items(recs: list[dict], split: str = "heldout") -> list[dict]:
    """Held-out library tier (EXPERIMENT.md measure 1): every A/B label at D1's own budget, any lesson
    (hit = plays label.best_move), plus our_turn C records as a calibration check (hit = plays the
    investigated move, which is NOT confirmed better there: a rise means the arm is drifting, not learning)."""
    out = []
    for r in recs:
        if r.get("split") != split or r["kind"] != "our_turn":
            continue
        lab = r.get("label")
        if lab:
            out.append({"fen": r["position"]["fen"], "move": lab["best_move"], "nodes": budget(r), "kind": "target",
                        "lesson": lab["lesson"]})
        elif r["confidence"] == "C" and r["moves"].get("investigated"):
            out.append({"fen": r["position"]["fen"], "move": r["moves"]["investigated"], "nodes": budget(r),
                        "kind": "calibration", "lesson": "C"})
    return out


def tier_summary(its, hits) -> dict:
    d = {}
    for les in sorted({it["lesson"] for it in its}):
        hs = [h for it, h in zip(its, hits) if it["lesson"] == les]
        d[les] = {"n": len(hs), "hit": round(sum(hs) / max(1, len(hs)), 4)}
    hs = [h for it, h in zip(its, hits) if it["kind"] == "target"]
    d["all_labels"] = {"n": len(hs), "hit": round(sum(hs) / max(1, len(hs)), 4)}
    return d


_E = None


def _engine(cmd, env, base_opts):
    global _E
    if _E is None:
        _E = chess.engine.SimpleEngine.popen_uci([cmd], env={**os.environ, **env})
        _E.configure({k: v for k, v in base_opts.items() if k in _E.options})
    return _E


def _chunk(args):
    cmd, env, base_opts, params, chunk = args
    e = _engine(cmd, env, base_opts)
    e.configure({k: int(v) for k, v in params.items()})
    hits = []
    for it in chunk:
        b = chess.Board(it["fen"])
        r = e.play(b, chess.engine.Limit(nodes=it["nodes"]), game=object())   # new game: fresh hash
        hits.append(r.move is not None and r.move.uci() == it["move"])
    return hits


def _stop(ex):
    """Worker processes hold a python-chess engine (non-daemon thread), so a normal shutdown would
    wait forever: terminate them; their engines exit when stdin closes."""
    procs = list(getattr(ex, "_processes", {}).values())
    ex.shutdown(wait=False, cancel_futures=True)
    for p in procs:
        p.terminate()


class Scorer:
    def __init__(self, cmd: str, env: dict, base_opts: dict, workers: int = 4):
        self.cmd, self.env, self.base_opts, self.workers = cmd, env, base_opts, workers
        self.ex = ProcessPoolExecutor(workers)

    def hits(self, its: list[dict], params: dict) -> list[bool]:
        n = self.workers * 4
        chunks = [its[i::n] for i in range(n)]
        res = list(self.ex.map(_chunk, [(self.cmd, self.env, self.base_opts, params, c) for c in chunks]))
        out = [None] * len(its)
        for i in range(n):
            for j, h in enumerate(res[i]):
                out[i + j * n] = h
        return out

    def J(self, its, params) -> float:
        h = self.hits(its, params)
        return sum(h) / len(h)


def summary(its, hits) -> dict:
    d = {}
    for key in ("target", "control"):
        hs = [h for it, h in zip(its, hits) if it["kind"] == key]
        d[key] = {"n": len(hs), "hit": round(sum(hs) / max(1, len(hs)), 4)}
    for les in SEARCH_LESSONS:
        hs = [h for it, h in zip(its, hits) if it["lesson"] == les]
        d[les] = {"n": len(hs), "hit": round(sum(hs) / max(1, len(hs)), 4)}
    d["J"] = round(sum(hits) / len(hits), 4)
    return d


def spsa(scorer: Scorer, its: list[dict], iters: int, seed: int, log_path: str, c_frac: float = 0.1,
         a_step: float = 0.1) -> dict:
    """Fishtest-style SPSA. c_i = c_frac * default (>= 2); theta_i += a_k * c_i * (J+ - J-) / 0.01 * delta_i,
    the step capped at c_i. Returns the final parameters (rounded) and the log."""
    rng = random.Random(seed)
    theta = {k: float(v) for k, v in PARAMS.items()}
    c0 = {k: max(2.0, c_frac * v) for k, v in PARAMS.items()}
    A = iters / 10
    log = []
    with open(log_path, "w") as f:
        for k in range(iters):
            ck = 1 / (k + 1) ** 0.101
            ak = a_step * (A + 1) ** 0.602 / (A + k + 1) ** 0.602
            delta = {p: rng.choice((-1, 1)) for p in theta}
            plus = {p: round(theta[p] + ck * c0[p] * delta[p]) for p in theta}
            minus = {p: round(theta[p] - ck * c0[p] * delta[p]) for p in theta}
            jp, jm = scorer.J(its, plus), scorer.J(its, minus)
            for p in theta:
                step = ak * ck * c0[p] * (jp - jm) / 0.01 * delta[p]
                step = max(-c0[p], min(c0[p], step))
                theta[p] = max(0.0, theta[p] + step)
            rec = {"iter": k, "J+": jp, "J-": jm, "theta": {p: round(v, 1) for p, v in theta.items()}}
            log.append(rec)
            f.write(json.dumps(rec) + "\n")
            f.flush()
    return {"params": {p: int(round(v)) for p, v in theta.items()}, "log": log}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="league.train_search")
    ap.add_argument("--library", required=True)
    ap.add_argument("--sf", required=True, help="SF18 tune build (margins as UCI options)")
    ap.add_argument("--net", required=True, help="D1 net")
    ap.add_argument("--out", required=True)
    ap.add_argument("--iters", type=int, default=200)
    ap.add_argument("--seed", type=int, default=850101)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--a-step", type=float, default=0.1, help="SPSA step scale (step ~ a * c_i * dJ/0.01)")
    ap.add_argument("--score-only", help="json file of params to score on train + heldout (no tuning)")
    ap.add_argument("--tier", nargs="*", help="held-out tier for arms NAME=NET[:PARAMS.json]; writes OUT/tier.json")
    a = ap.parse_args(argv)
    recs = [json.loads(l) for l in open(a.library)]
    env = {"CHESSLAB_NET": "small"}
    base = {"Threads": 1, "Hash": 16, "EvalFileSmall": a.net}
    sc = Scorer(a.sf, env, base, a.workers)
    os.makedirs(a.out, exist_ok=True)
    tr = items(recs, "train")
    if a.tier:
        its = tier_items(recs, "heldout")
        res = {}
        for spec in a.tier:
            name, _, rest = spec.partition("=")
            net, _, pj = rest.partition(":")
            params = PARAMS if not pj else json.load(open(pj)).get("params")
            sc2 = Scorer(a.sf, env, {**base, "EvalFileSmall": net}, a.workers)
            hits = sc2.hits(its, params)
            _stop(sc2.ex)
            res[name] = {"net": net, "params": params, **tier_summary(its, hits)}
            print(name, json.dumps(res[name]), flush=True)
        json.dump(res, open(os.path.join(a.out, "tier.json"), "w"), indent=1)
        _stop(sc.ex)
        return
    if a.score_only:
        params = json.load(open(a.score_only))
        params = params.get("params", params)
        res = {}
        for split in ("train", "heldout"):
            its = items(recs, split)
            res[split] = {"default": summary(its, sc.hits(its, PARAMS)), "tuned": summary(its, sc.hits(its, params))}
        print(json.dumps(res, indent=1))
        _stop(sc.ex)
        return
    j0 = summary(tr, sc.hits(tr, PARAMS))
    print(json.dumps({"train_items": len(tr), "default": j0}), flush=True)
    res = spsa(sc, tr, a.iters, a.seed, os.path.join(a.out, "spsa.jsonl"), a_step=a.a_step)
    j1 = summary(tr, sc.hits(tr, res["params"]))
    out = {"seed": a.seed, "iters": a.iters, "a_step": a.a_step, "train_items": len(tr), "default": j0, "tuned": j1,
           "params": res["params"], "defaults": PARAMS}
    json.dump(out, open(os.path.join(a.out, "arm-s.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))
    _stop(sc.ex)


if __name__ == "__main__":
    main()
