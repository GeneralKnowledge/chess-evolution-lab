"""Uncertainty diagnostic U1 (league/ideas/UNCERTAINTY.md): evaluation only, held-out split only.

python -m league.uncertainty --library ideas-v1-all.jsonl --sf18 OFFICIAL_SF18 --lab-sf PATCHED_SF18 \
    --model K0=net --model D1=net --model V=net --out DIR [--workers 4]
"""

from __future__ import annotations

import json
import math
import os
from concurrent.futures import ProcessPoolExecutor

import chess
import chess.engine

from .ideas import MATE
from .train_search import budget

CATS = ("engine_uncertain", "reversal", "near_equivalent", "inferior", "clearly_superior", "search_dependent", "moderate",
        "unclassified")
BINS = ((-1e9, -100), (-100, -30), (-30, 30), (30, 100), (100, 1e9))


def _cp(score: chess.engine.PovScore, pov: bool) -> int:
    v = score.pov(pov).score(mate_score=MATE)
    return max(-1000, min(1000, v))


def child(eng, fen: str, mv: str, nodes: int) -> int:
    """Score of `mv` from the mover's view: analyse the child with a fresh hash."""
    b = chess.Board(fen)
    pov = b.turn
    b.push_uci(mv)
    if b.is_checkmate():
        return 1000
    if b.is_game_over(claim_draw=False):
        return 0
    return _cp(eng.analyse(b, chess.engine.Limit(nodes=nodes), game=object())["score"], pov)


def categorise(m: float, s: float, confirm: list[float]) -> str:
    if any((c > 0) != (m > 0) and abs(c) >= 10 for c in confirm if c is not None):
        return "engine_uncertain"
    if abs(m) >= 30 and (s > 0) != (m > 0) and abs(s) >= 10:
        return "reversal"
    if abs(m) < 30 and all(abs(c) < 50 for c in confirm if c is not None):
        return "near_equivalent"
    if m <= -30:
        return "inferior"
    if m >= 100 and all(c is not None and c >= 50 for c in confirm):
        return "clearly_superior"
    if m >= 30 and s < m / 2:
        return "search_dependent"
    return "moderate" if m >= 30 else "unclassified"


def positions(recs: list[dict]) -> list[dict]:
    out = []
    for r in recs:
        if r.get("split") != "heldout":
            continue
        mv = r["moves"]
        a = r["analysis"]
        if not mv.get("ours") or not mv.get("investigated") or a["deep"].get("margin") is None:
            continue
        conf = [v.get("margin") for k, v in a.items() if k.startswith("confirm:")]
        out.append({"id": r["id"], "kind": r["kind"], "fen": r["position"]["fen"], "ours": mv["ours"],
                    "inv": mv["investigated"], "m": a["deep"]["margin"], "deep_ours": a["deep"]["ours"],
                    "deep_inv": a["deep"]["investigated"], "confirm": conf, "nodes": budget(r),
                    "label": (r.get("label") or {}).get("lesson"), "confidence": r["confidence"]})
    return out


_E = {}


def _eng(key, cmd, env, opts):
    if key not in _E:
        e = chess.engine.SimpleEngine.popen_uci([cmd], env={**os.environ, **env})
        e.configure({k: v for k, v in opts.items() if k in e.options})
        _E[key] = e
    return _E[key]


def _shallow(args):
    cmd, chunk, nodes = args
    e = _eng("shallow", cmd, {}, {"Threads": 1, "Hash": 16})
    return [child(e, p["fen"], p["inv"], nodes) - child(e, p["fen"], p["ours"], nodes) for p in chunk]


def _model(args):
    name, cmd, net, chunk = args
    e = _eng(name, cmd, {"CHESSLAB_NET": "small"}, {"Threads": 1, "Hash": 16, "EvalFileSmall": net})
    out = []
    for p in chunk:
        b = chess.Board(p["fen"])
        lim = chess.engine.Limit(nodes=p["nodes"])
        mv = e.play(b, lim, game=object()).move.uci()
        sc = {}
        for k in ("inv", "ours"):
            info = e.analyse(b, lim, root_moves=[chess.Move.from_uci(p[k])], game=object())
            sc[k] = _cp(info["score"], b.turn)
        out.append({"choice": mv, "d": sc["inv"] - sc["ours"]})
    return out


def _deep(args):
    cmd, chunk = args
    e = _eng("deep", cmd, {}, {"Threads": 1, "Hash": 16})
    return [child(e, fen, mv, 1_000_000) for fen, mv in chunk]


def _par(ex, fn, items, make, n):
    chunks = [items[i::n] for i in range(n)]
    res = list(ex.map(fn, [make(c) for c in chunks]))
    out = [None] * len(items)
    for i in range(n):
        for j, v in enumerate(res[i]):
            out[i + j * n] = v
    return out


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    z, p = 1.96, k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, c - h), min(1.0, c + h))


def summarise(ps: list[dict], models: list[str]) -> dict:
    out = {"n": len(ps), "categories": {}, "bins": {}}
    for cat in CATS + ("all",):
        sub = [p for p in ps if cat == "all" or p["cat"] == cat]
        row = {"n": len(sub)}
        for mname in models:
            r = [p["res"][mname] for p in sub]
            k_sw = sum(x["choice"] == p["inv"] for x, p in zip(r, sub))
            k_keep = sum(x["choice"] == p["ours"] for x, p in zip(r, sub))
            agree = [((x["d"] > 0) == (p["m"] > 0)) for x, p in zip(r, sub) if abs(p["m"]) >= 10 and x["d"] != 0]
            row[mname] = {
                "switch": round(k_sw / max(1, len(sub)), 3), "switch_ci": [round(v, 3) for v in wilson(k_sw, len(sub))],
                "keep": round(k_keep / max(1, len(sub)), 3),
                "other": round(1 - (k_sw + k_keep) / max(1, len(sub)), 3),
                "regret": round(sum(x["regret"] for x in r) / max(1, len(r)), 1),
                "sign_agree": round(sum(agree) / max(1, len(agree)), 3), "sign_n": len(agree),
                "abs_d_minus_m": round(sum(abs(x["d"] - p["m"]) for x, p in zip(r, sub)) / max(1, len(sub)), 1)}
        out["categories"][cat] = row
    for lo, hi in BINS:
        key = f"{'' if lo < -1e8 else int(lo)}..{'' if hi > 1e8 else int(hi)}"
        sub = [p for p in ps if lo <= p["m"] < hi]
        row = {"n": len(sub)}
        for mname in models:
            for grp, cats in (("reliable", ("clearly_superior", "search_dependent", "moderate", "near_equivalent", "inferior")),
                              ("unreliable", ("engine_uncertain", "reversal"))):
                g = [p for p in sub if p["cat"] in cats]
                k = sum(p["res"][mname]["choice"] == p["inv"] for p in g)
                row[f"{mname}_{grp}"] = {"n": len(g), "switch": round(k / max(1, len(g)), 3),
                                         "ci": [round(v, 3) for v in wilson(k, len(g))]}
        out["bins"][key] = row
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="league.uncertainty")
    ap.add_argument("--library", required=True)
    ap.add_argument("--sf18", required=True, help="official SF18 (shallow 20k and deep 1M scoring)")
    ap.add_argument("--lab-sf", required=True, help="patched SF18 that forces the small net (CHESSLAB_NET=small)")
    ap.add_argument("--model", action="append", required=True, help="NAME=NET")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    ps = positions([json.loads(l) for l in open(a.library)])
    models = [m.split("=", 1) for m in a.model]
    n = a.workers * 4
    with ProcessPoolExecutor(a.workers) as ex:
        procs = list(getattr(ex, "_processes", {}).values())
        s = _par(ex, _shallow, ps, lambda c: (a.sf18, c, 20_000), n)
        for p, sv in zip(ps, s):
            p["s"] = sv
            p["cat"] = categorise(p["m"], sv, p["confirm"])
            p["res"] = {}
        for name, net in models:
            r = _par(ex, _model, ps, lambda c, name=name, net=net: (name, a.lab_sf, net, c), n)
            for p, x in zip(ps, r):
                p["res"][name] = x
        need = sorted({(p["fen"], x["choice"]) for p in ps for x in p["res"].values()
                       if x["choice"] not in (p["inv"], p["ours"])})
        dv = dict(zip(need, _par(ex, _deep, need, lambda c: (a.sf18, c), n)))
        procs = list(getattr(ex, "_processes", {}).values()) or procs
        for p in ps:
            best = max(p["deep_inv"], p["deep_ours"])
            for x in p["res"].values():
                c = x["choice"]
                v = p["deep_inv"] if c == p["inv"] else p["deep_ours"] if c == p["ours"] else dv[(p["fen"], c)]
                x["deep_choice"] = v
                x["regret"] = max(-1000, min(1000, best - v))
        ex.shutdown(wait=False, cancel_futures=True)
        for pr in procs:
            pr.terminate()
    with open(os.path.join(a.out, "u1-positions.jsonl"), "w") as f:
        for p in ps:
            f.write(json.dumps(p) + "\n")
    summ = summarise(ps, [m[0] for m in models])
    summ["deep_scored_other_moves"] = len(need)
    json.dump(summ, open(os.path.join(a.out, "u1-summary.json"), "w"), indent=1)
    print(json.dumps(summ["categories"], indent=1))


if __name__ == "__main__":
    main()
