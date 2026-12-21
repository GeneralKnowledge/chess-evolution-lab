"""Every lost game becomes data: collect losses and missed wins, triage them, and hand
them to the deeper loss analyser (the chess lab's e1/pgnloss.py) as an external tool.

Triage here is cheap and uses only what the PGN already holds (both engines' own
evals per move). It marks a likely turning point: the candidate's first move after
which the opponent's eval, from its own side, reaches `swing` centipawns and stays
there. It is a pointer for the analyser, not a verdict: Stockfish's eval is not
treated as truth. The analyser re-searches deeper, uses tablebases where they apply
and an independent engine, and only its output should feed training targets.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess

from . import pgn

SWING = 150          # cp, opponent's view, sustained to the end of the game
WIN_THRESHOLD = 300  # cp, candidate's own view, for "missed win" (won position not converted)


def _fen_at(start_fen: str | None, sans: list[str], ply: int) -> str | None:
    try:
        import chess
    except ImportError:
        return None
    b = chess.Board(start_fen) if start_fen else chess.Board()
    for s in sans[:ply]:
        b.push_san(s)
    return b.fen()


def triage_game(g: pgn.Game, cand: str, swing: int = SWING, win: int = WIN_THRESHOLD) -> dict | None:
    s = g.score_for(cand)
    if s is None:
        return None
    cand_white = g.white == cand
    ev = g.evals()
    cand_ev = [(i, cp) for i, w, cp, _ in ev if w == cand_white and cp is not None]
    opp_ev = [(i, cp) for i, w, cp, _ in ev if w != cand_white and cp is not None]
    kind = None
    if s == 0.0:
        kind = "loss"
    elif s == 0.5 and any(cp >= win for _, cp in cand_ev):
        kind = "missed_win"
    if kind is None:
        return None
    turn = None
    if kind == "loss":
        # earliest opponent eval from which it stays >= swing until the end
        for k in range(len(opp_ev)):
            if all(cp >= swing for _, cp in opp_ev[k:]):
                turn = opp_ev[k][0] - 1          # the candidate move just before
                break
    else:
        best = max(cand_ev, key=lambda x: x[1])
        after = [x for x in cand_ev if x[0] > best[0] and x[1] < win]
        turn = after[0][0] if after else None
    sans = [m for m, _ in g.moves]
    out = {"kind": kind, "cand_white": cand_white, "result": g.result, "plies": len(sans),
           "termination": g.tags.get("Termination"), "start_fen": g.fen}
    if turn is not None and turn >= 0:
        ce = next((cp for i, cp in reversed(cand_ev) if i <= turn), None)
        oe = next((cp for i, cp in opp_ev if i > turn), None)
        out.update(turn_ply=turn, turn_move=sans[turn], fen_before=_fen_at(g.fen, sans, turn),
                   cand_eval_at_turn=ce, opp_eval_after=oe,
                   hint=("eval_disagreement" if ce is not None and oe is not None and ce > -50 and oe >= swing
                         else "already_worse" if ce is not None and ce <= -swing else "unclear"))
    return out


def collect(run_dirs: list[str], out_dir: str, analyser: str | None = None) -> dict:
    """Write losses.jsonl + losses.pgn under out_dir; run the analyser if given.

    `analyser` is a command template, e.g.
      'python3 ~/chesslab/e1/pgnloss.py {pgn} --out {out}'
    with {pgn} = losses.pgn, {out} = <out_dir>/analysis, {jsonl} = losses.jsonl and
    {cand} = the candidate's PGN name (only when all runs share one candidate)."""
    os.makedirs(out_dir, exist_ok=True)
    recs, texts = [], []
    for d in run_dirs:
        man = json.load(open(os.path.join(d, "manifest.json")))
        cand = man["config"]["candidate"]["name"]
        opp = man["config"]["opponent"]["name"]
        games = pgn.read(os.path.join(d, "games.pgn"))
        for g in games:
            t = triage_game(g, cand)
            if t:
                t.update(run=os.path.basename(d), round=g.round, opponent=opp, candidate=cand,
                         oset=man["config"]["openings"]["set"], role=man["config"]["openings"]["role"],
                         seed=man["config"]["openings"]["seed"], competition=man["config"].get("competition"))
                recs.append(t)
                texts.append(g.text.rstrip() + "\n\n")
    jl = os.path.join(out_dir, "losses.jsonl")
    with open(jl, "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    pg = os.path.join(out_dir, "losses.pgn")
    with open(pg, "w") as f:
        f.writelines(texts)
    summary = {"games": len(recs), "losses": sum(r["kind"] == "loss" for r in recs),
               "missed_wins": sum(r["kind"] == "missed_win" for r in recs),
               "hints": _count(r.get("hint", "none") for r in recs), "jsonl": jl, "pgn": pg}
    if analyser and recs:
        out = os.path.join(out_dir, "analysis")
        os.makedirs(out, exist_ok=True)
        cands = sorted({r["candidate"] for r in recs})
        if "{cand}" in analyser and len(cands) != 1:
            raise ValueError(f"analyser needs one candidate, runs have {cands}")
        cmd = analyser.format(pgn=shlex.quote(pg), out=shlex.quote(out), jsonl=shlex.quote(jl),
                              cand=shlex.quote(cands[0]))
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        with open(os.path.join(out, "analyser.log"), "w") as f:
            f.write(f"$ {cmd}\n{p.stdout}{p.stderr}")
        summary["analyser"] = {"cmd": cmd, "returncode": p.returncode, "dir": out}
    json.dump(summary, open(os.path.join(out_dir, "summary.json"), "w"), indent=1)
    return summary


def _count(xs):
    d = {}
    for x in xs:
        d[x] = d.get(x, 0) + 1
    return d
