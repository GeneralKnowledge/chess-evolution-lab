"""Engine-agnostic loss analysis: where and why did a candidate lose?

A port of the chess lab's e1/pgnloss.py (same turn/decisive definitions, same JSON
layout) with every engine pluggable through UCI, so it works for engines that are not
Stockfish with a swapped net:

  judge      scores every position of the game (default: official SF 18, 50k nodes,
             fresh hash per position). It is stronger than the players, not an oracle.
  verify     an optional second, independent judge re-scores the turn position before
             and after the move; the record is `verified` only if both judges agree
             the move lost >= 50 cp. Only verified records should become training targets.
  syzygy     optional tablebase directory: positions with few enough pieces get the
             tablebase result (exact) instead of a judge score.
  reference  the comparison engine: what would it play at the turn? Default: the match
             opponent, rebuilt from the run manifest with the same limits.
  deeper     the candidate itself, rebuilt from the manifest, searching `deeper` times
             its match budget at the turn.

Turn: the first candidate move that lost >= 50 cp after which the judge never brought
the position back within 50 cp of the start (and it is >= 100 cp worse). Decisive: the
first ply from which the candidate stays at <= -300. For draws: the candidate's worst
move after its peak (a missed win).

Flags at the turn (several can hold), and one primary label in this priority:
  conversion      the candidate had been >= +150 earlier (it was winning)
  shared          the reference plays the same move (a blind spot it shares with
                  Stockfish at that budget: hard, not a weakness of ours alone)
  search          with `deeper` x budget the candidate plays a different, better move
                  (judge-rated): a search-horizon or budget problem
  missed_tactic   the judge's best move was forcing and the played move lost >= 100 cp
  defence         the candidate was already <= -50 when it moved
  eval_error      the candidate's own reported score at the turn is >= 100 cp more
                  optimistic than the judge's score after its move (it misjudged)
  ranking         none of the above: it picked the wrong move with its own eval

Four further labels sit beside the primary label (see `labels`): opening (turn within
10 plies of book exit), endgame (<= 12 pieces, or no queens and <= 2 minor/major pieces
per side), time (clock games only: < 10% of the base clock left or >= 3x the median
think) and blunder (>= 200 cp drop, confirmed >= 200 cp by the second judge). The
summary gives every category's share of turning moves with a 95% Wilson interval.
"""

from __future__ import annotations

import io
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

import math
import re

import chess
import chess.engine
import chess.pgn
import chess.syzygy

from .pgn import EVAL

CLIP = 1000
MATE = 100000


@dataclass(frozen=True)
class UciSpec:
    """How to start an engine and how long it thinks (one of nodes/depth/movetime ms)."""

    name: str
    cmd: str
    args: tuple = ()
    options: tuple = ()
    limit: tuple = ()
    env: tuple = ()

    def open(self) -> chess.engine.SimpleEngine:
        kw = {"env": {**os.environ, **dict(self.env)}} if self.env else {}
        e = chess.engine.SimpleEngine.popen_uci([self.cmd, *self.args], **kw)
        opts = {k: v for k, v in self.options if k in e.options and not e.options[k].is_managed()}
        if opts:
            e.configure(opts)
        return e

    def limit_obj(self, scale: float = 1.0) -> chess.engine.Limit:
        d = dict(self.limit)
        if "nodes" in d:
            return chess.engine.Limit(nodes=max(1, int(d["nodes"] * scale)))
        if "depth" in d:
            # one doubling of effort ~ one more ply: 4x budget = +2 plies
            return chess.engine.Limit(depth=max(1, d["depth"] + max(0, round(math.log2(scale)))))
        if "movetime" in d:
            return chess.engine.Limit(time=d["movetime"] * scale / 1000)
        raise ValueError(f"{self.name}: analysis needs a nodes, depth or movetime limit, got {d}")

    def as_dict(self):
        return {"name": self.name, "cmd": self.cmd, "args": list(self.args), "options": dict(self.options),
                "limit": dict(self.limit), "env": dict(self.env)}


def from_manifest(engine_desc: dict, fallback_nodes: int | None = None) -> UciSpec:
    """Rebuild a match engine from manifest.json. Time controls (tc) have no fixed budget:
    they are replaced by `fallback_nodes` (e.g. the median nodes per move from the PGN)."""
    lim = {k: v for k, v in engine_desc["limit"].items() if k in ("nodes", "depth", "movetime")}
    if not lim:
        if not fallback_nodes:
            raise ValueError(f"{engine_desc['name']} played with {engine_desc['limit']}; give a fixed budget")
        lim = {"nodes": fallback_nodes}
    return UciSpec(engine_desc["name"], engine_desc["cmd"], tuple(engine_desc.get("args", ())),
                   tuple(sorted(engine_desc.get("options", {}).items())), tuple(sorted(lim.items())),
                   tuple(sorted(engine_desc.get("env", {}).items())))


def _score(info, pov) -> int:
    s = info["score"].pov(pov)
    if s.is_mate():
        m = s.mate()
        return (MATE - abs(m)) * (1 if m > 0 else -1)
    return s.score()


def phase(b: chess.Board) -> str:
    """By material, not move numbers: non-pawn material (N/B=3, R=5, Q=9) of both sides.
    Start = 62. Endgame <= 26 (e.g. R+B vs R+B); opening = all minor/major pieces still on
    (>= 58) and fullmove <= 15; otherwise middlegame."""
    val = {chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
    m = sum(val.get(p.piece_type, 0) for p in b.piece_map().values())
    if m <= 26:
        return "endgame"
    if m >= 58 and b.fullmove_number <= 15:
        return "opening"
    return "middlegame"


@dataclass
class Job:
    pgn: str
    cand: str
    judge: UciSpec
    reference: UciSpec | None
    candidate: UciSpec | None
    verify: UciSpec | None = None
    deeper: float = 4.0
    syzygy: str | None = None
    conv_cp: int = 150
    meta: dict = field(default_factory=dict)
    tc: str | None = None            # the candidate's clock ("10+0.1") for the time label; None = no clock


def _tb_score(tb, b: chess.Board, pov) -> int | None:
    if tb is None or chess.popcount(b.occupied) > 7 or b.castling_rights:
        return None
    try:
        wdl = tb.probe_wdl(b)
    except (KeyError, chess.syzygy.MissingTableError):
        return None
    v = 0 if wdl in (-1, 0, 1) else (MATE - 200 if wdl > 0 else -(MATE - 200))   # cursed/blessed = draw
    return v if b.turn == pov else -v


def _comment(node) -> str:
    c = getattr(node, "comment", None)
    return c if isinstance(c, str) else " ".join(getattr(node, "comments", []) or [])


def said_cp(comment: str | None) -> int | None:
    """The mover's own score from a fastchess comment ('+0.25/6 ...', '-M3/12 ...')."""
    m = EVAL.match(comment or "")
    if not m:
        return None
    t = m.group(1)
    neg = t.startswith("-")
    t = t.lstrip("+-")
    if t.startswith("M"):
        v = MATE - int(t[1:] or 0)
    else:
        v = round(float(t) * 100)
    return -v if neg else v


def _clip(v):
    return max(-CLIP, min(CLIP, v))


def analyse_game(job: Job) -> dict | None:
    g = chess.pgn.read_game(io.StringIO(job.pgn))
    side = chess.WHITE if g.headers["White"] == job.cand else chess.BLACK
    if g.headers.get("Black") != job.cand and g.headers.get("White") != job.cand:
        return None
    res = g.headers["Result"]
    if res not in ("1-0", "0-1", "1/2-1/2"):
        return None
    won = res != "1/2-1/2" and (res == "1-0") == (side == chess.WHITE)
    if won:
        return None
    draw = res == "1/2-1/2"
    board = g.board()
    fens, moves, movers, cand_said, cand_think = [board.fen()], [], [], {}, {}
    node = g
    while node.variations:
        node = node.variation(0)
        mv = node.move
        if board.turn == side:
            com = _comment(node)
            if (v := said_cp(com)) is not None:
                cand_said[len(moves)] = v
            if (t := THINK.search(com)):
                cand_think[len(moves)] = float(t.group(1))
        moves.append(mv)
        movers.append(board.turn)
        board.push(mv)
        fens.append(board.fen())
    if draw and max([_clip(v) for v in cand_said.values()] or [0]) < job.conv_cp:
        return None                                   # an ordinary draw, not a missed win
    tb = None
    if job.syzygy:
        tb = chess.syzygy.open_tablebase(job.syzygy)
    judge = job.judge.open()
    S, jbest, src = [], [], []
    try:
        for fen in fens:
            b = chess.Board(fen)
            if b.is_checkmate():
                v, bm, s_ = (-MATE if b.turn == side else MATE), None, "rules"
            elif b.is_game_over(claim_draw=False):
                v, bm, s_ = 0, None, "rules"
            elif (t := _tb_score(tb, b, side)) is not None:
                v, bm, s_ = t, None, "syzygy"
            else:
                info = judge.analyse(b, job.judge.limit_obj(), game=object())
                v, bm, s_ = _score(info, side), (info.get("pv") or [None])[0], "judge"
            S.append(_clip(v))
            jbest.append(bm.uci() if bm else None)
            src.append(s_)
    finally:
        judge.quit()
        if tb is not None:
            tb.close()
    n = len(fens)
    start = S[0]
    cmoves = [k for k in range(len(moves)) if movers[k] == side]
    delta = {k: S[k] - S[k + 1] for k in cmoves}
    turn = None
    for k in cmoves:
        if delta[k] >= 50 and all(s <= start - 50 for s in S[k + 1:]) and S[k + 1] <= start - 100:
            turn = k
            break
    if draw:
        peak = max(range(n), key=lambda i: S[i])
        after = [k for k in cmoves if k >= peak]
        turn = max(after, key=lambda k: delta[k]) if after else None
    if turn is None and cmoves:
        turn = max(cmoves, key=lambda k: delta[k])
    decisive = None
    if not draw:
        for k in range(n):
            if all(s <= -300 for s in S[k:]):
                decisive = k
                break
    rec = {"result": "draw" if draw else "loss", "side": "white" if side else "black", "start": start,
           "plies": len(moves), "curve": S, "sources": {x: src.count(x) for x in set(src)}, **job.meta}
    if turn is None:
        rec["turn"] = None
        return rec
    tb_board = chess.Board(fens[turn])
    played = moves[turn]
    jb = chess.Move.from_uci(jbest[turn]) if jbest[turn] else None
    forcing = bool(jb) and (tb_board.is_capture(jb) or tb_board.gives_check(jb) or jb.promotion is not None)

    ref_move = deep_move = None
    deep_better = False
    if job.reference:
        e = job.reference.open()
        try:
            ref_move = e.play(tb_board, job.reference.limit_obj(), game=object()).move.uci()
        finally:
            e.quit()
    if job.candidate:
        e = job.candidate.open()
        try:
            deep_move = e.play(tb_board, job.candidate.limit_obj(job.deeper), game=object()).move.uci()
        finally:
            e.quit()
        if deep_move != played.uci():
            j = job.judge.open()
            try:
                b2 = tb_board.copy()
                b2.push(chess.Move.from_uci(deep_move))
                after_deep = _score(j.analyse(b2, job.judge.limit_obj(), game=object()), side)
            finally:
                j.quit()
            deep_better = _clip(after_deep) - S[turn + 1] >= 50
            rec["deep_after"] = _clip(after_deep)

    verified = None
    if job.verify:
        e = job.verify.open()
        try:
            before = _score(e.analyse(tb_board, job.verify.limit_obj(), game=object()), side)
            b2 = tb_board.copy()
            b2.push(played)
            after = _score(e.analyse(b2, job.verify.limit_obj(), game=object()), side)
        finally:
            e.quit()
        verified = _clip(before) - _clip(after) >= 50 or draw
        rec["verify_loss"] = _clip(before) - _clip(after)

    said = cand_said.get(turn)
    flags = {
        "conversion": max(S[:turn + 1]) >= job.conv_cp,
        "shared": ref_move == played.uci() if ref_move else False,
        "search": deep_better,
        "missed_tactic": forcing and jb != played and delta[turn] >= 100,
        "defence": S[turn] <= -50,
        "eval_error": said is not None and _clip(said) - S[turn + 1] >= 100,
    }
    flags["ranking"] = not any(flags[k] for k in ("shared", "search", "eval_error"))
    rec.update({"turn": turn, "turn_move": tb_board.fullmove_number, "turn_phase": phase(tb_board),
                "turn_loss": delta[turn], "turn_before": S[turn], "played": played.uci(),
                "ref_move": ref_move, "deep_move": deep_move, "judge_move": jbest[turn],
                "cand_said": said, "fen": fens[turn], "flags": flags, "verified": verified,
                "decisive": decisive,
                "decisive_phase": phase(chess.Board(fens[decisive])) if decisive is not None else None})
    rec["primary"] = primary(rec)
    rec["labels"], rec["label_info"] = labels(rec, tb_board, cand_think, job.tc)
    return rec


THINK = re.compile(r"\s(\d+(?:\.\d+)?)s\b")
OPENING_PLIES = 10
BLUNDER_CP = 200


def is_endgame(b: chess.Board) -> bool:
    """At most 12 pieces on the board (kings and pawns included), or no queens and at
    most 2 minor/major pieces per side."""
    if chess.popcount(b.occupied) <= 12:
        return True
    if b.queens:
        return False
    minor_major = lambda c: sum(len(b.pieces(t, c)) for t in (chess.KNIGHT, chess.BISHOP, chess.ROOK))
    return minor_major(chess.WHITE) <= 2 and minor_major(chess.BLACK) <= 2


def parse_tc(tc: str) -> tuple[float, float] | None:
    """fastchess tc 'base+inc' or 'moves/base+inc' (seconds) -> (base, inc); None if not a clock."""
    if not tc or tc == "inf":
        return None
    t = tc.split("/")[-1]
    base, _, inc = t.partition("+")
    return float(base), float(inc or 0)


def labels(rec: dict, board: chess.Board, think: dict, tc: str | None) -> tuple[list, dict]:
    """The four P0 labels, beside the primary label (several can hold):
    opening  the turning move is within 10 plies of leaving book (games start at book exit)
    endgame  the turn position is an endgame (is_endgame)
    time     clock games only: the turning move was played with under 10% of the base
             clock left, or took >= 3x the candidate's median think in that game
    blunder  the judge's drop is >= 200 cp and the second judge confirms >= 200 cp"""
    out, info = [], {}
    k = rec["turn"]
    if k < OPENING_PLIES:
        out.append("opening")
    if is_endgame(board):
        out.append("endgame")
    clock = parse_tc(tc) if tc else None
    if clock and k in think:
        base, inc = clock
        own = sorted(think.values())
        med = own[len(own) // 2]
        used_before = sum(t for i, t in think.items() if i < k)
        n_before = sum(1 for i in think if i < k)
        left = base + inc * n_before - used_before
        info.update(clock_left=round(left, 3), think=think[k], median_think=med)
        if left < 0.1 * base or (med > 0 and think[k] >= 3 * med):
            out.append("time")
    vl = rec.get("verify_loss")
    if rec["turn_loss"] >= BLUNDER_CP and vl is not None and vl >= BLUNDER_CP:
        out.append("blunder")
    return out, info


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def primary(r) -> str:
    f = r["flags"]
    for k in ("conversion", "shared", "search", "missed_tactic", "defence", "eval_error", "ranking"):
        if f.get(k):
            return k
    return "other"


def summarise(recs: list[dict]) -> dict:
    turned = [r for r in recs if r.get("turn") is not None]
    ph = ("opening", "middlegame", "endgame")
    out = {"games": len(recs), "losses": sum(r["result"] == "loss" for r in recs),
           "draws_from_advantage": sum(r["result"] == "draw" for r in recs), "with_turn": len(turned),
           "verified": sum(r.get("verified") is True for r in turned),
           "unverified": sum(r.get("verified") is False for r in turned)}
    out["turn_phase"] = {v: sum(r.get("turn_phase") == v for r in turned) for v in ph}
    out["decisive_phase"] = {v: sum(r.get("decisive_phase") == v for r in recs) for v in ph}
    ttd = {f"{x}->{y}": sum(r.get("turn_phase") == x and r.get("decisive_phase") == y for r in turned)
           for x in ph for y in ph}
    out["turn_to_decisive"] = {k: v for k, v in ttd.items() if v}
    out["primary"], out["flags"], out["labels"] = {}, {}, {}
    for r in turned:
        out["primary"][r["primary"]] = out["primary"].get(r["primary"], 0) + 1
        for k, v in r["flags"].items():
            out["flags"][k] = out["flags"].get(k, 0) + int(bool(v))
        for lab in r.get("labels", []):
            out["labels"][lab] = out["labels"].get(lab, 0) + 1
    # share of turning moves per category with a 95% Wilson interval (P2's table)
    n = len(turned)
    out["shares"] = {f"{grp}:{k}": {"n": v, "of": n, "share": v / n if n else 0.0, "ci95": wilson(v, n)}
                     for grp in ("primary", "flags", "labels") for k, v in out[grp].items()}
    vt = [r for r in turned if r.get("verified")]
    out["verified_primary"] = {}
    for r in vt:
        out["verified_primary"][r["primary"]] = out["verified_primary"].get(r["primary"], 0) + 1
    return out


def jobs_from_runs(run_dirs, judge, verify=None, reference="opponent", deeper=4.0, syzygy=None,
                   conv_cp=150, max_games=0, swap=False) -> list[Job]:
    """swap=True analyses the run's opponent as the engine under study (its losses, its probes)."""
    jobs = []
    for d in run_dirs:
        man = json.load(open(os.path.join(d, "manifest.json")))["config"]
        cand, opp = man["candidate"], man["opponent"]
        if swap:
            cand, opp = opp, cand
        nodes = _median_nodes(os.path.join(d, "games.pgn"))
        ref = (from_manifest(opp, nodes.get(opp["name"])) if reference == "opponent"
               else reference if isinstance(reference, UciSpec) else None)
        cspec = from_manifest(cand, nodes.get(cand["name"])) if deeper else None
        tc = cand["limit"].get("tc")
        with open(os.path.join(d, "games.pgn")) as f:
            while (g := chess.pgn.read_game(f)) is not None:
                jobs.append(Job(str(g), cand["name"], judge, ref, cspec, verify, deeper, syzygy, conv_cp, tc=tc,
                                meta={"run": os.path.basename(d), "opponent": opp["name"],
                                      "round": int(g.headers.get("Round", "0").split(".")[0]),
                                      "oset": man["openings"]["set"], "role": man["openings"]["role"]}))
    return jobs[:max_games] if max_games else jobs


def _median_nodes(pgn_path) -> dict:
    import re
    per: dict[str, list[int]] = {}
    with open(pgn_path) as f:
        while (g := chess.pgn.read_game(f)) is not None:
            node, b = g, g.board()
            while node.variations:
                node = node.variation(0)
                m = re.search(r"n=(\d+)", _comment(node))
                if m:
                    who = g.headers["White"] if b.turn == chess.WHITE else g.headers["Black"]
                    per.setdefault(who, []).append(int(m.group(1)))
                b.push(node.move)
    return {k: sorted(v)[len(v) // 2] for k, v in per.items() if v}


def run(jobs: list[Job], out_path: str, workers: int = 1, args: dict | None = None) -> dict:
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            recs = [r for r in ex.map(analyse_game, jobs) if r is not None]
    else:
        recs = [r for r in map(analyse_game, jobs) if r is not None]
    summ = summarise(recs)
    json.dump({"args": args or {}, "summary": summ, "games": recs}, open(out_path, "w"))
    return summ
