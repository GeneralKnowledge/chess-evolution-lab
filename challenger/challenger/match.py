"""One match: a candidate against one opponent, on paired openings, with full records.

Run directory:
  manifest.json   engines (cmd, sha256, options, limit), openings (set, role, seed,
                  ids, file sha256), fastchess command and commit, machine, code
  openings.epd    the exact openings played, in order (round k = line k)
  games.pgn       every game, with engine evals/depth/nodes per move
  pairs.jsonl     one line per opening: both games and the pair score (candidate view)
  result.json     pentanomial Elo with 95% CI, WDL, incomplete pairs, terminations
  fastchess.log   raw output
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass

from evolution_core.experiments.manifest import capture

from . import hardware, pgn, stats
from .engines import Engine
from .openings import opening_id, write_epd

BAD_TERMINATIONS = ("time forfeit", "illegal move", "disconnect", "stall", "abandoned")


@dataclass
class MatchSpec:
    candidate: Engine
    opponent: Engine
    openings: list            # FENs; each is played twice with colours reversed
    oset: str
    role: str
    seed: int
    concurrency: int = 1
    threads_per_game: int | None = None
    adjudicate: bool = False   # resign/draw adjudication (faster, but changes the games)
    label: str = ""
    competition: str | None = None


def fastchess_cmd(spec: MatchSpec, fastchess: str, book: str, pgn_out: str) -> list[str]:
    cand, opp = spec.candidate, spec.opponent
    if cand.name == opp.name:
        raise ValueError("candidate and opponent need different names")
    cmd = [fastchess, *cand.fastchess_args(), *opp.fastchess_args(),
           "-openings", f"file={book}", "format=epd", "order=sequential",
           "-games", "2", "-rounds", str(len(spec.openings)), "-repeat",
           "-concurrency", str(spec.concurrency),
           "-pgnout", f"file={pgn_out}", "nodes=true",
           "-report", "penta=true", "-ratinginterval", "0", "-recover"]
    if spec.adjudicate:
        cmd += ["-resign", "movecount=3", "score=1000", "-draw", "movenumber=40", "movecount=8", "score=10"]
    return cmd


def pair_records(games: list[pgn.Game], cand: str, openings: list[str], meta: dict) -> tuple[list[dict], list[dict]]:
    by_round: dict[int, list[pgn.Game]] = {}
    for g in games:
        by_round.setdefault(g.round, []).append(g)
    pairs, incomplete = [], []
    for r, fen in enumerate(openings, start=1):
        gs = by_round.get(r, [])
        rec = {"round": r, "opening": opening_id(fen), "fen": fen, **meta, "games": []}
        ok = len(gs) == 2
        for g in gs:
            s = g.score_for(cand)
            term = g.tags.get("Termination", "")
            rec["games"].append({"cand_white": g.white == cand, "result": g.result, "score": s,
                                 "termination": term, "plies": len(g.moves)})
            if s is None or term in BAD_TERMINATIONS:
                ok = False
            if g.fen and g.fen.split()[:4] != fen.split()[:4]:
                raise RuntimeError(f"round {r}: game started from {g.fen}, expected {fen}")
        if ok and {x["cand_white"] for x in rec["games"]} != {True, False}:
            ok = False
        if ok:
            rec["pair_score"] = sum(x["score"] for x in rec["games"])
            pairs.append(rec)
        else:
            incomplete.append(rec)
    return pairs, incomplete


def run(spec: MatchSpec, out: str, fastchess: str, extra_manifest: dict | None = None,
        fastchess_commit: str | None = None) -> dict:
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    if os.path.exists(os.path.join(out, "result.json")):
        raise FileExistsError(f"{out} already holds a finished match")
    tpg = spec.threads_per_game or max(int(spec.candidate.opts.get("Threads", 1)), int(spec.opponent.opts.get("Threads", 1)))
    timed = any(k in e.lim for e in (spec.candidate, spec.opponent) for k in ("tc", "movetime"))
    # time-limited games keep one CPU free for fastchess and the OS (node/depth games don't care)
    hardware.check_threads(spec.concurrency, tpg, reserve=1 if timed and (os.cpu_count() or 1) > 2 else 0)
    book = write_epd(spec.openings, os.path.join(out, "openings.epd"))
    # engines with environment variables run through wrapper scripts in the run dir;
    # the manifest keeps the real command and the env (describe() of the original)
    launch = MatchSpec(**{**spec.__dict__, "candidate": spec.candidate.launcher(out),
                          "opponent": spec.opponent.launcher(out)})
    pgn_out = os.path.join(out, "games.pgn")
    cmd = fastchess_cmd(launch, fastchess, book, pgn_out)
    meta = {"oset": spec.oset, "role": spec.role, "seed": spec.seed, "opponent": spec.opponent.name,
            "candidate": spec.candidate.name, "competition": spec.competition}
    man = capture(config={"candidate": spec.candidate.describe(), "opponent": spec.opponent.describe(),
                          "openings": {"set": spec.oset, "role": spec.role, "seed": spec.seed,
                                       "n": len(spec.openings),
                                       "sha256": hashlib.sha256(open(book, "rb").read()).hexdigest()},
                          "concurrency": spec.concurrency, "threads_per_game": tpg,
                          "adjudicate": spec.adjudicate, "label": spec.label, "competition": spec.competition,
                          "fastchess": {"cmd": cmd, "commit": fastchess_commit}},
                  seeds={spec.role: [spec.seed]}, packages=["evolution-core"],
                  extra={"hardware": hardware.fingerprint(), **(extra_manifest or {})},
                  cwd=os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1)
    t = time.time()
    # fastchess writes config.json into its working directory: keep it with the run
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=out)
    with open(os.path.join(out, "fastchess.log"), "w") as f:
        f.write(p.stdout + p.stderr)
    if p.returncode != 0:
        raise RuntimeError(f"fastchess exited {p.returncode}; see {out}/fastchess.log")
    games = pgn.read(pgn_out)
    pairs, incomplete = pair_records(games, spec.candidate.name, spec.openings, meta)
    with open(os.path.join(out, "pairs.jsonl"), "w") as f:
        for r in pairs + incomplete:
            f.write(json.dumps(r) + "\n")
    wdl = [0, 0, 0]
    for r in pairs:
        for g in r["games"]:
            wdl[{1.0: 0, 0.5: 1, 0.0: 2}[g["score"]]] += 1
    res = {"candidate": spec.candidate.name, "opponent": spec.opponent.name, **meta,
           "seconds": round(time.time() - t, 1), "incomplete_pairs": len(incomplete),
           "terminations": _count(g.tags.get("Termination", "") for g in games)}
    if pairs:
        res["elo"] = stats.pentanomial([r["pair_score"] for r in pairs], tuple(wdl)).as_dict()
    with open(os.path.join(out, "result.json"), "w") as f:
        json.dump(res, f, indent=1)
    return res


def _count(xs):
    d = {}
    for x in xs:
        d[x] = d.get(x, 0) + 1
    return d


def load_pairs(run_dir: str) -> list[dict]:
    return [json.loads(x) for x in open(os.path.join(run_dir, "pairs.jsonl")) if x.strip()]
