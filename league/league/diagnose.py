"""E1: a diagnostic report for every lost game and every missed win.

Built on the Challenger Lab's analyser (challenger.analyse: judge curve, turning move,
second-judge verification, deeper replay). For each turning move it adds probes that
sort the mistake on two axes:

WHAT went wrong (several can hold)
  tactical     a combination was missed or allowed: the judge's refutation of the played
               move, or the judge's own best move, wins >= 2 pawns of material within
               6 plies or mates; motifs named where found (fork, pin, hanging piece,
               discovered attack, mating attack)
  positional   no tactic: the move is worse for quiet reasons; the report lists what
               changed against the judge's move (exchange, pawn structure, weak squares
               in our camp, king shelter, bishop pair)
  endgame      the turn position is an endgame: conversion, defence, king activity,
               tablebase-range positions

WHY it went wrong (the distinction that matters for what to fix)
  search       our engine KNOWS better but did not find it: shown both moves
               (UCI searchmoves), it scores the judge's move higher at its budget
               (`selection`) or at 4x (`budget`); or a 4x search plays a better move; or
               its choice changes back and forth across budgets (`unstable`). `horizon`
               is noted beside: it was >= 100 cp too optimistic and its own eval met the
               judge's within two moves.
  evaluation   our engine does NOT know better: even when shown the judge's move, at its
               budget and at 4x, it still prefers the move it played, and 4x does not change
               its choice. The net (or the eval) misjudges the resulting positions.
  time         clock games only: the move was played in a hurry (< 0.5x its median think)
               while more budget changes the choice, or under 10% of the base clock,
               or it took >= 3x its median think
  opponent_modelling  the opponent's actual reply was not the reply our engine expected
               (its principal variation), and our own eval dropped >= 100 cp after it

The verdicts come from the judge and our own engine at the stated budgets; they are
evidence for a category, not proof. Only `verified` turns (both judges agree) should
feed the Ideas Library or training (E3).
"""

from __future__ import annotations

import io
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace

import chess
import chess.engine
import chess.pgn

from challenger.analyse import (THINK, Job, _clip, _comment, _score, analyse_game, is_endgame, jobs_from_runs,
                                parse_tc, said_cp, wilson)

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
KNOWS_CP = 30          # shown both moves, our engine prefers the judge's by at least this
SWING = 2              # pawns of material for a tactic
HORIZON_CP = 150
MATEISH = 90000


def material(b: chess.Board, side: bool) -> int:
    return sum(VAL[p.piece_type] * (1 if p.color == side else -1) for p in b.piece_map().values())


def settle(x: chess.Board, limit: int = 6) -> chess.Board:
    """Finish a pending exchange: while the last move captured and the square can be
    recaptured, recapture with the cheapest piece (a crude static exchange)."""
    x = x.copy()
    for _ in range(limit):
        if not x.move_stack:
            break
        last = x.peek()
        y = x.copy()
        y.pop()
        if not y.is_capture(last):
            break
        sq = last.to_square
        att = [a for a in x.attackers(x.turn, sq)
               if chess.Move(a, sq) in x.legal_moves or chess.Move(a, sq, chess.QUEEN) in x.legal_moves]
        if not att:
            break
        a = min(att, key=lambda q: VAL[x.piece_type_at(q)] or 100)
        mv = chess.Move(a, sq, chess.QUEEN) if chess.Move(a, sq, chess.QUEEN) in x.legal_moves else chess.Move(a, sq)
        x.push(mv)
    return x


def _pv_swing(b: chess.Board, pv: list, side: bool, plies: int = 6) -> int:
    """Material won by `side` (in pawns) along the first plies of pv, after any pending
    exchange at the end of the line is finished (so a capture that will be recaptured
    is not a gain, and a short engine PV still counts the recapture)."""
    m0 = material(b, side)
    x = b.copy()
    for mv in pv[:plies]:
        if mv not in x.legal_moves:
            break
        x.push(mv)
    return max(0, material(settle(x), side) - m0)


def hanging(b: chess.Board, side: bool) -> set:
    """Squares of `side`'s pieces (not king, not pawns) that are attacked and either
    undefended or attacked by something cheaper."""
    out = set()
    for sq, p in b.piece_map().items():
        if p.color != side or p.piece_type in (chess.KING, chess.PAWN):
            continue
        att = b.attackers(not side, sq)
        if not att:
            continue
        cheapest = min(VAL[b.piece_type_at(a)] or 100 for a in att)
        if not b.attackers(side, sq) or cheapest < VAL[p.piece_type]:
            out.add(sq)
    return out


def motifs(b: chess.Board, played: chess.Move, refutation: list, side: bool, mate_after: bool) -> list[str]:
    """Named motifs in the opponent's refutation of `played` (b = position before it)."""
    out = []
    a = b.copy()
    a.push(played)
    if mate_after:
        out.append("mating_attack")
    new_hang = hanging(a, side) - hanging(b, side)
    if new_hang:
        out.append("hanging_piece")
    if not refutation or refutation[0] not in a.legal_moves:
        return out
    r1 = refutation[0]
    pinned_before = {sq for sq, p in a.piece_map().items() if p.color == side and a.is_pinned(side, sq)}
    c = a.copy()
    c.push(r1)
    pinned_after = {sq for sq, p in c.piece_map().items() if p.color == side and c.is_pinned(side, sq)}
    if pinned_after - pinned_before:
        out.append("pin")
    mover = c.piece_at(r1.to_square)
    if mover:
        targets = [sq for sq in c.attacks(r1.to_square)
                   if (p := c.piece_at(sq)) and p.color == side and
                   (p.piece_type == chess.KING or VAL[p.piece_type] > VAL[mover.piece_type] or not c.attackers(side, sq))]
        if len(targets) >= 2:
            out.append("fork")
    # discovered attack: our pieces newly attacked by an opponent piece other than the mover
    def attacked_by_others(x: chess.Board, skip: int | None):
        s = set()
        for sq, p in x.piece_map().items():
            if p.color == side and p.piece_type != chess.PAWN:
                if any(att != skip for att in x.attackers(not side, sq)):
                    s.add(sq)
        return s
    if attacked_by_others(c, r1.to_square) - attacked_by_others(a, None):
        out.append("discovered_attack")
    return out


def pawn_features(b: chess.Board, side: bool) -> dict:
    files = [chess.square_file(s) for s in b.pieces(chess.PAWN, side)]
    opp = b.pieces(chess.PAWN, not side)
    doubled = sum(files.count(f) - 1 for f in set(files))
    isolated = sum(1 for f in files if (f - 1) not in files and (f + 1) not in files)
    passed = 0
    for s in b.pieces(chess.PAWN, side):
        f, r = chess.square_file(s), chess.square_rank(s)
        ahead = [o for o in opp if abs(chess.square_file(o) - f) <= 1 and
                 (chess.square_rank(o) > r if side == chess.WHITE else chess.square_rank(o) < r)]
        passed += not ahead
    # holes: squares in our camp (ranks 3-4 from our side, files c-f) no pawn of ours can attack again
    holes = 0
    for f in range(2, 6):
        for rr in (2, 3):
            r = rr if side == chess.WHITE else 7 - rr
            guard = [s for s in b.pieces(chess.PAWN, side) if abs(chess.square_file(s) - f) == 1 and
                     (chess.square_rank(s) < r if side == chess.WHITE else chess.square_rank(s) > r)]
            holes += not guard
    k = b.king(side)
    shelter = 0
    if k is not None:
        kf, kr = chess.square_file(k), chess.square_rank(k)
        d = 1 if side == chess.WHITE else -1
        for s in b.pieces(chess.PAWN, side):
            if abs(chess.square_file(s) - kf) <= 1 and 0 < (chess.square_rank(s) - kr) * d <= 2:
                shelter += 1
    return {"doubled": doubled, "isolated": isolated, "passed": passed, "holes": holes, "king_shelter": shelter,
            "bishop_pair": int(len(b.pieces(chess.BISHOP, side)) >= 2)}


def positional_diff(b: chess.Board, played: chess.Move, best: chess.Move | None, side: bool) -> dict:
    """What the played move changed compared with the judge's move (our side minus theirs)."""
    if best is None:
        return {}
    x, y = b.copy(), b.copy()
    x.push(played)
    y.push(best)
    fx, fy = pawn_features(x, side), pawn_features(y, side)
    gx, gy = pawn_features(x, not side), pawn_features(y, not side)
    worse = []
    for k, bad_if_more in (("doubled", True), ("isolated", True), ("holes", True), ("passed", False),
                           ("king_shelter", False), ("bishop_pair", False)):
        dx = fx[k] - fy[k]
        if (dx > 0) == bad_if_more and dx != 0:
            worse.append(f"own_{k}")
        do = gx[k] - gy[k]
        if k in ("passed", "bishop_pair") and do > 0:
            worse.append(f"their_{k}")
    if b.is_capture(played) and not b.is_capture(best):
        worse.append("exchange")
    return {"worse": worse, "played": fx, "judge_move": fy}


def king_centre_distance(b: chess.Board, side: bool) -> float | None:
    k = b.king(side)
    if k is None:
        return None
    return max(abs(chess.square_file(k) - 3.5), abs(chess.square_rank(k) - 3.5))


@dataclass
class DJob:
    job: Job
    budgets: tuple = (0.25, 0.5, 1.0, 2.0, 4.0)


def _game_lists(pgn_text: str, side: bool):
    g = chess.pgn.read_game(io.StringIO(pgn_text))
    b = g.board()
    moves, said, think = [], {}, {}
    node = g
    while node.variations:
        node = node.variation(0)
        if b.turn == side:
            c = _comment(node)
            if (v := said_cp(c)) is not None:
                said[len(moves)] = _clip(v)
            if (t := THINK.search(c)):
                think[len(moves)] = float(t.group(1))
        moves.append(node.move)
        b.push(node.move)
    return moves, said, think


def diagnose_game(dj: DJob) -> dict | None:
    job = dj.job
    rec = analyse_game(job)
    if rec is None or rec.get("turn") is None:
        return rec
    side = chess.WHITE if rec["side"] == "white" else chess.BLACK
    k = rec["turn"]
    b = chess.Board(rec["fen"])
    played = chess.Move.from_uci(rec["played"])
    jb = chess.Move.from_uci(rec["judge_move"]) if rec.get("judge_move") else None
    moves, said, think = _game_lists(job.pgn, side)
    d: dict = {}

    # judge lines: the refutation of the played move, and the judge's own line
    j = job.judge.open()
    try:
        a = b.copy()
        a.push(played)
        ref_info = j.analyse(a, job.judge.limit_obj(), game=object())
        best_info = j.analyse(b, job.judge.limit_obj(), game=object())
    finally:
        j.quit()
    refut = ref_info.get("pv") or []
    best_pv = best_info.get("pv") or []
    mate_after = abs(_score(ref_info, side)) >= MATEISH and _score(ref_info, side) < 0
    allowed = _pv_swing(a, refut, not side)
    missed = _pv_swing(b, best_pv, side) if jb and jb != played else 0
    mot = motifs(b, played, refut, side, mate_after)
    d["tactic"] = {"allowed_swing": allowed, "missed_swing": missed, "motifs": mot,
                   "refutation": [m.uci() for m in refut[:6]], "judge_line": [m.uci() for m in best_pv[:6]]}
    tactical = mate_after or allowed >= SWING or missed >= SWING or bool(set(mot) & {"fork", "pin", "mating_attack"})

    # our engine at several budgets (stability), its expected reply, and both root moves forced
    cand = job.candidate
    budget_moves, pv1 = {}, None
    forced = {}
    if cand is not None:
        e = cand.open()
        try:
            for s in dj.budgets:
                info = e.analyse(b, cand.limit_obj(s), game=object())
                pv = info.get("pv") or []
                budget_moves[str(s)] = pv[0].uci() if pv else None
                if s == 1.0 and len(pv) > 1:
                    pv1 = pv[1]
            if jb and jb != played:
                for tag, mv in (("played", played), ("judge_move", jb)):
                    for s in (1.0, 4.0):
                        info = e.analyse(b, cand.limit_obj(s), root_moves=[mv], game=object())
                        forced[f"{tag}@{s:g}x"] = _clip(_score(info, side))
        finally:
            e.quit()
    seq = [budget_moves[str(s)] for s in dj.budgets if str(s) in budget_moves]
    distinct = len(set(x for x in seq if x))
    m1 = budget_moves.get("1.0")
    unstable = distinct >= 3 or (m1 is not None and m1 != budget_moves.get("0.5") and m1 != budget_moves.get("2.0")
                                 and budget_moves.get("0.5") == budget_moves.get("2.0"))
    knows = knows4 = None
    if forced:
        knows = forced["judge_move@1x"] - forced["played@1x"] >= KNOWS_CP
        knows4 = forced["judge_move@4x"] - forced["played@4x"] >= KNOWS_CP
    own_next = [said[i] for i in sorted(said) if i > k][:3]
    # horizon: optimistic by >= 100 cp at the turn, and its own eval meets the judge's
    # within its next two moves (it saw the problem as soon as it got closer)
    S = rec["curve"]
    own_later = [(i, said[i]) for i in sorted(said) if i > k][:2]
    horizon = bool(said.get(k) is not None and said[k] - S[k + 1] >= 100 and
                   any(abs(v - S[i]) <= 60 for i, v in own_later))
    reproduced = m1 == rec["played"] if m1 else None
    d["search_probe"] = {"budget_moves": budget_moves, "unstable": unstable, "forced": forced,
                         "knows_at_1x": knows, "knows_at_4x": knows4, "deeper_finds_better": rec["flags"]["search"],
                         "horizon": horizon, "own_evals_after": own_next, "reproduced": reproduced}

    # opponent modelling: did the opponent's reply surprise us, and did it hurt?
    reply = moves[k + 1] if k + 1 < len(moves) else None
    surprised = bool(reply and pv1 and reply != pv1)
    hurt = said.get(k) is not None and own_next and said[k] - own_next[0] >= 100
    d["opponent"] = {"expected_reply": pv1.uci() if pv1 else None, "actual_reply": reply.uci() if reply else None,
                     "reply_was_judge_refutation": bool(reply and refut and reply == refut[0]),
                     "surprised": surprised, "hurt": bool(hurt)}

    # endgame details
    eg = is_endgame(b)
    if eg:
        x, y = b.copy(), b.copy()
        x.push(played)
        if jb:
            y.push(jb)
        d["endgame"] = {"conversion": rec["flags"]["conversion"], "defence": rec["flags"]["defence"],
                        "tablebase_range": chess.popcount(b.occupied) <= 7,
                        "king_centre_played": king_centre_distance(x, side),
                        "king_centre_judge": king_centre_distance(y, side) if jb else None}
        kc, kj = d["endgame"]["king_centre_played"], d["endgame"]["king_centre_judge"]
        d["endgame"]["king_activity"] = kc is not None and kj is not None and kc > kj

    # positional (only meaningful when it was not a tactic)
    if not tactical:
        d["positional"] = positional_diff(b, played, jb, side)

    # time allocation (clock games)
    clock = parse_tc(job.tc) if job.tc else None
    time_labels = []
    if clock and think:
        own = sorted(think.values())
        med = own[len(own) // 2]
        t = think.get(k)
        if t is not None and med > 0:
            if t < 0.5 * med and budget_moves.get("2.0") not in (None, rec["played"]):
                time_labels.append("hurried")
            if t >= 3 * med:
                time_labels.append("overspent")
        if "time" in rec.get("labels", []) and rec.get("label_info", {}).get("clock_left", 1e9) < 0.1 * clock[0]:
            time_labels.append("low_clock")
        d["time"] = {"labels": time_labels, "think": t, "median_think": med}

    what = [w for w, on in (("tactical", tactical), ("positional", not tactical and not eg), ("endgame", eg)) if on]
    # search: it knows better (shown both moves) at its budget or at 4x, a bigger budget
    # finds a better move, or its choice is unstable; evaluation: none of these.
    if knows or knows4 or rec["flags"]["search"] or unstable:
        cause = "search"
    elif knows is False:
        cause = "evaluation"
    else:
        cause = "unclear"
    why = [cause] + (["time"] if time_labels else []) + (["opponent_modelling"] if surprised and hurt else [])
    d["what"], d["why"], d["cause"] = what, why, cause
    d["search_kind"] = ([x for x, on in (("selection", knows), ("budget", knows4 and not knows or rec["flags"]["search"]),
                                         ("unstable", unstable), ("horizon", horizon),
                                         ("history", reproduced is False)) if on] if cause == "search" else [])
    rec["diagnosis"] = d
    return rec


def summarise(recs: list[dict]) -> dict:
    t = [r for r in recs if r.get("diagnosis")]
    n = len(t)
    def share(pred):
        k = sum(1 for r in t if pred(r))
        lo, hi = wilson(k, n)
        return {"n": k, "of": n, "share": k / n if n else 0.0, "ci95": [lo, hi]}
    out = {"games": len(recs), "diagnosed": n, "verified": sum(1 for r in t if r.get("verified"))}
    out["what"] = {w: share(lambda r, w=w: w in r["diagnosis"]["what"]) for w in ("tactical", "positional", "endgame")}
    out["cause"] = {c: share(lambda r, c=c: r["diagnosis"]["cause"] == c) for c in ("search", "evaluation", "unclear")}
    out["why_extra"] = {c: share(lambda r, c=c: c in r["diagnosis"]["why"]) for c in ("time", "opponent_modelling")}
    mot = {}
    for r in t:
        for m in r["diagnosis"]["tactic"]["motifs"]:
            mot[m] = mot.get(m, 0) + 1
    out["motifs"] = mot
    out["search_signals"] = {s: share(lambda r, s=s: bool(r["diagnosis"]["search_probe"].get(s)))
                             for s in ("knows_at_1x", "knows_at_4x", "deeper_finds_better", "unstable", "horizon")}
    out["not_reproduced"] = share(lambda r: r["diagnosis"]["search_probe"].get("reproduced") is False)
    out["by_opponent"] = {}
    for r in t:
        o = out["by_opponent"].setdefault(r.get("opponent", "?"), {"n": 0, "search": 0, "evaluation": 0, "tactical": 0})
        o["n"] += 1
        o[r["diagnosis"]["cause"]] = o.get(r["diagnosis"]["cause"], 0) + 1
        o["tactical"] += "tactical" in r["diagnosis"]["what"]
    return out


def run(run_dirs: list[str], out_path: str, judge, verify, workers: int = 1, max_games: int = 0,
        deeper: float = 4.0, syzygy: str | None = None, args: dict | None = None, swap: bool = False) -> dict:
    jobs = jobs_from_runs(run_dirs, judge, verify, "opponent", deeper, syzygy, max_games=max_games, swap=swap)
    djs = [DJob(j) for j in jobs]
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            recs = [r for r in ex.map(diagnose_game, djs) if r is not None]
    else:
        recs = [r for r in map(diagnose_game, djs) if r is not None]
    summ = summarise(recs)
    with open(out_path, "w") as f:
        json.dump({"args": args or {}, "summary": summ, "games": recs}, f)
    with open(os.path.splitext(out_path)[0] + ".md", "w") as f:
        f.write(report_md(summ, recs))
    return summ


def _pct(s):
    return f"{s['n']}/{s['of']} ({100 * s['share']:.0f}%, 95% {100 * s['ci95'][0]:.0f}-{100 * s['ci95'][1]:.0f}%)"


def report_md(summ: dict, recs: list[dict]) -> str:
    L = ["# League diagnostic report (E1)", "",
         f"{summ['games']} lost games or missed wins, {summ['diagnosed']} with a turning move, "
         f"{summ['verified']} verified by the second judge.", "",
         "## What went wrong", ""]
    L += [f"- {k}: {_pct(v)}" for k, v in summ["what"].items()]
    L += ["", "## Why: evaluation or search", ""]
    L += [f"- {k}: {_pct(v)}" for k, v in summ["cause"].items()]
    L += [f"- also {k}: {_pct(v)}" for k, v in summ["why_extra"].items()]
    L += ["", "Search signals: " + "; ".join(f"{k} {_pct(v)}" for k, v in summ["search_signals"].items()),
          "", f"Turning move not reproduced by a fresh search at the match budget (it depended on game "
          f"history such as hash contents): {_pct(summ['not_reproduced'])}",
          "", "Motifs: " + (", ".join(f"{k} {v}" for k, v in sorted(summ["motifs"].items())) or "none"), "",
          "## Games", "", "| run | round | opponent | result | move | played | judge | loss cp | what | why | verified |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in recs:
        dg = r.get("diagnosis")
        if not dg:
            continue
        L.append(f"| {r.get('run')} | {r.get('round')} | {r.get('opponent')} | {r['result']} | {r['turn_move']} | "
                 f"{r['played']} | {r.get('judge_move')} | {r['turn_loss']} | {', '.join(dg['what'])}"
                 f"{' (' + ', '.join(dg['tactic']['motifs']) + ')' if dg['tactic']['motifs'] else ''} | "
                 f"{', '.join(dg['why'])}{' (' + ', '.join(dg['search_kind']) + ')' if dg.get('search_kind') else ''} | "
                 f"{r.get('verified')} |")
    return "\n".join(L) + "\n"
