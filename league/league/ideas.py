"""E3: the Chess Ideas Library. Evidence about positions and decisions, not a list of
"correct" moves. The data contract is frozen in league/ideas/CONTRACT.md (ideas/1); this
module builds records that follow it.

Two kinds of record:
  our_turn        a turning move from E1: our move vs the judge's move at our turn
  opponent_choice an opponent's move that differs from what our engine would play in the
                  same position, taken from the plies before our turning move

For every record the investigated move and our move are both scored by
  deep      Stockfish 18 at 1M nodes per child position (fresh hash)
  confirm   Stockfish 17.1 (different nets, same lineage) and Ethereal 14 (independent
            architecture, hand-crafted eval), each scoring both child positions
  tablebase exact result where the position is in range and a Syzygy directory is given
and our engine (D1) is asked what it does with the position: replayed through the game
in one process at its match budget (exact for node-limited single-thread games), then
MultiPV 4 at 1x and 4x and with each move forced. Nothing is a training label unless the
confidence rules in CONTRACT.md say so.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import chess
import chess.engine
import chess.pgn
import chess.syzygy

from challenger.analyse import UciSpec, _clip, _comment, _score, from_manifest, phase
from challenger.openings import key as fen_key

SCHEMA = "ideas/1"
MATE = 100000
# confidence thresholds (CONTRACT.md, frozen with ideas/1)
DEEP_CP = 50            # deep margin for a label
DEEP_ES = 0.04          # ... and in expected score (so +650 vs +700 is not a label)
CONFIRM_CP = 30         # a confirmer agrees if its margin is at least this
CONTRADICT_CP = -10     # a confirmer contradicts if it prefers the other move by more than this
DECIDED_CP = 600        # both moves leave the position decided the same way
OPP_CHOICES_PER_GAME = 3
OPP_WINDOW = 12         # plies before our turning move searched for opponent choices


def expected_score(cp: float) -> float:
    """Stockfish's normalisation makes 100 cp about a 50% win chance; this logistic is a
    plain monotone map to [0, 1] so margins near +/-600 cp count for little."""
    return 1 / (1 + math.exp(-cp / 120))


def es_margin(a: float, b: float) -> float:
    return expected_score(a) - expected_score(b)


def _child_score(eng, b: chess.Board, mv: chess.Move, limit: chess.engine.Limit, pov) -> tuple[int, list]:
    x = b.copy()
    x.push(mv)
    if x.is_checkmate():
        return (MATE if x.turn != pov else -MATE), []
    if x.is_game_over(claim_draw=False):
        return 0, []
    info = eng.analyse(x, limit, game=object())
    return _clip(_score(info, pov)), [m.uci() for m in (info.get("pv") or [])[:8]]


def _tb(tb, b: chess.Board, mv: chess.Move, pov) -> int | None:
    if tb is None:
        return None
    x = b.copy()
    x.push(mv)
    if chess.popcount(x.occupied) > 7 or x.castling_rights:
        return None
    try:
        w = tb.probe_wdl(x)
    except (KeyError, chess.syzygy.MissingTableError):
        return None
    v = 0 if w in (-1, 0, 1) else (1000 if w > 0 else -1000)
    return v if x.turn == pov else -v


@dataclass
class Engines:
    deep: UciSpec
    confirm: tuple          # (UciSpec, ...)
    syzygy: str | None = None


def score_pair(E: Engines, b: chess.Board, ours: chess.Move, other: chess.Move, pov) -> dict:
    """Both moves scored by the deep engine and each confirmer, from `pov`."""
    out = {}
    for role, spec in [("deep", E.deep)] + [(f"confirm:{s.name}", s) for s in E.confirm]:
        e = spec.open()
        try:
            so, pvo = _child_score(e, b, ours, spec.limit_obj(), pov)
            sx, pvx = _child_score(e, b, other, spec.limit_obj(), pov)
            mp = None
            if role == "deep":
                info = e.analyse(b, spec.limit_obj(), multipv=4, game=object())
                mp = [{"move": i["pv"][0].uci(), "score": _clip(_score(i, pov))} for i in info if i.get("pv")]
        finally:
            e.quit()
        out[role] = {"engine": spec.as_dict(), "ours": so, "investigated": sx, "margin": sx - so,
                     "es_margin": round(es_margin(sx, so), 4), "pv_ours": pvo, "pv_investigated": pvx}
        if mp is not None:
            out[role]["multipv"] = mp
    if E.syzygy:
        tb = chess.syzygy.open_tablebase(E.syzygy)
        try:
            to, tx = _tb(tb, b, ours, pov), _tb(tb, b, other, pov)
        finally:
            tb.close()
        if to is not None and tx is not None:
            out["tablebase"] = {"ours": to, "investigated": tx, "margin": tx - to}
    return out


def confidence(ev: dict) -> tuple[str, list[str]]:
    """(level, rejection reasons). A = confirmed, B = likely, C = ambiguous (kept, never a
    label), R = rejected (kept with reasons)."""
    reasons = []
    if "tablebase" in ev:
        m = ev["tablebase"]["margin"]
        return ("A", []) if m > 0 else ("R", ["tablebase_not_better"])
    d = ev["deep"]
    if d["margin"] <= 0:
        reasons.append("deep_prefers_ours")
    if min(abs(d["ours"]), abs(d["investigated"])) >= DECIDED_CP and (d["ours"] > 0) == (d["investigated"] > 0):
        reasons.append("already_decided")
    if 0 < d["margin"] < DEEP_CP or (d["margin"] > 0 and d["es_margin"] < DEEP_ES):
        reasons.append("margin_too_small")
    conf = [v for k, v in ev.items() if k.startswith("confirm:")]
    agree = sum(c["margin"] >= CONFIRM_CP for c in conf)
    contra = [c for c in conf if c["margin"] < CONTRADICT_CP]
    if contra:
        reasons.append("confirmer_prefers_ours")
    if "deep_prefers_ours" in reasons or "already_decided" in reasons:
        return "R", reasons
    if "margin_too_small" in reasons:
        return "C", reasons
    if conf and agree == len(conf):
        return "A", []
    if agree >= 1 and not contra:
        return "B", []
    return "C", reasons + (["confirmers_disagree"] if not contra else [])


def d1_response(cand: UciSpec, game: chess.pgn.Game, ply: int, side, investigated: chess.Move,
                played: chess.Move | None, exact_replay: bool) -> dict:
    """What our engine does with this position. Replay (one process, same budget, the
    game's own history) when the game was node-limited; then fresh MultiPV and forced."""
    board = game.board()
    moves = list(game.mainline_moves())
    out = {"replay": None}
    e = cand.open()
    try:
        if exact_replay:
            mism = 0
            g = object()
            b = board.copy()
            for i, mv in enumerate(moves[:ply + 1]):
                if b.turn == side:
                    r = e.play(b, cand.limit_obj(), game=g, info=chess.engine.INFO_SCORE | chess.engine.INFO_PV)
                    if i == ply:
                        out["replay"] = {"move": r.move.uci(), "score": _clip(_score(r.info, side)) if r.info.get("score") else None,
                                         "pv": [m.uci() for m in (r.info.get("pv") or [])[:8]],
                                         "matches_game": played is not None and r.move == played,
                                         "earlier_mismatches": mism}
                    elif r.move != mv:
                        mism += 1
                b.push(mv)
        b = board.copy()
        for mv in moves[:ply]:
            b.push(mv)
        for s in (1.0, 4.0):
            info = e.analyse(b, cand.limit_obj(s), multipv=4, game=object())
            out[f"multipv@{s:g}x"] = [{"move": i["pv"][0].uci(), "score": _clip(_score(i, side))} for i in info if i.get("pv")]
            forced = {}
            for tag, mv in (("investigated", investigated), ("ours", played)):
                if mv is None:
                    continue
                fi = e.analyse(b, cand.limit_obj(s), root_moves=[mv], game=object())
                forced[tag] = _clip(_score(fi, side))
            out[f"forced@{s:g}x"] = forced
    finally:
        e.quit()
    inv = investigated.uci()
    m1 = [x["move"] for x in out["multipv@1x"]]
    m4 = [x["move"] for x in out["multipv@4x"]]
    choice = (out["replay"] or {}).get("move") or (m1[0] if m1 else None)
    f1, f4 = out["forced@1x"], out["forced@4x"]
    prefers_when_shown_1x = "ours" in f1 and f1["investigated"] - f1["ours"] >= 30
    prefers_when_shown_4x = "ours" in f4 and f4["investigated"] - f4["ours"] >= 30
    if choice == inv:
        status = "found"
    elif inv in m1:
        status = "considered_rejected"      # searched it among its top 4, ranked it lower
    else:
        status = "not_considered"
    out.update({"choice": choice, "status": status, "found_at_4x": bool(m4) and m4[0] == inv,
                "prefers_investigated_when_shown_1x": prefers_when_shown_1x,
                "prefers_investigated_when_shown_4x": prefers_when_shown_4x})
    # what kind of fix this position asks for
    if status == "found":
        out["lesson"] = "none"
    elif prefers_when_shown_1x:
        out["lesson"] = "search_selection"        # knows when shown: ordering/pruning/selection
    elif out["found_at_4x"] or prefers_when_shown_4x:
        out["lesson"] = "search_budget"           # finds it with more search
    else:
        out["lesson"] = "evaluation"              # still prefers its own move: values it wrong
    return out


def _signature(b: chess.Board) -> str:
    """Near-duplicate key: same pawn structure and same material, side to move ignored."""
    pw = "".join(sorted(chess.square_name(s) + ("w" if c else "b") for c in (True, False)
                        for s in b.pieces(chess.PAWN, c)))
    mat = "".join(str(len(b.pieces(t, c))) for c in (True, False) for t in range(2, 6))
    return hashlib.sha1((pw + "|" + mat).encode()).hexdigest()[:16]


@dataclass
class Task:
    kind: str
    pgn: str
    ply: int
    side: bool
    investigated: str
    ours: str | None
    meta: dict
    cand: UciSpec
    exact_replay: bool
    engines: Engines
    e1: dict | None = None


def build_record(t: Task) -> dict:
    g = chess.pgn.read_game(io.StringIO(t.pgn))
    b = g.board()
    moves = list(g.mainline_moves())
    for mv in moves[:t.ply]:
        b.push(mv)
    inv = chess.Move.from_uci(t.investigated)
    ours = chess.Move.from_uci(t.ours) if t.ours else None
    pov = t.side
    rec = {"schema": SCHEMA, "kind": t.kind,
           "position": {"fen": b.fen(), "fen_key": fen_key(b.fen()), "side_to_move": "white" if b.turn else "black",
                        "phase": phase(b), "pieces": chess.popcount(b.occupied), "signature": _signature(b)},
           "provenance": t.meta, "ply": t.ply,
           "moves": {"ours": t.ours, "investigated": t.investigated,
                     "opponent_played": moves[t.ply].uci() if t.kind == "opponent_choice" else None}}
    if ours is None:
        rec["confidence"], rec["reasons"] = "R", ["no_comparison_move"]
        return rec
    rec["analysis"] = score_pair(t.engines, b, ours, inv, pov)
    rec["confidence"], rec["reasons"] = confidence(rec["analysis"])
    # replay only makes sense for our own side's moves (our engine never played the other side)
    rec["d1"] = d1_response(t.cand, g, t.ply, pov, inv, ours, t.exact_replay and t.kind == "our_turn")
    if t.e1:
        rec["e1"] = t.e1
    rec["classification"] = classify(rec)
    rec["label"] = ({"best_move": t.investigated, "over": t.ours, "deep_margin": rec["analysis"]["deep"]["margin"],
                     "lesson": rec["d1"]["lesson"]} if rec["confidence"] in ("A", "B") and rec["d1"]["lesson"] != "none"
                    else None)
    rec["id"] = hashlib.sha256(f"{rec['position']['fen_key']}|{t.meta.get('game_id')}|{t.ply}|{t.kind}".encode()).hexdigest()[:20]
    return rec


def classify(rec: dict) -> dict:
    if rec.get("e1"):
        what = rec["e1"]["what"]
        what = "mixed" if len(what) > 1 else what[0]
        return {"what": what, "why": rec["e1"]["cause"], "lesson": rec["d1"]["lesson"]}
    b = chess.Board(rec["position"]["fen"])
    from .diagnose import _pv_swing, is_endgame
    inv = chess.Move.from_uci(rec["moves"]["investigated"])
    pv = [chess.Move.from_uci(m) for m in rec["analysis"]["deep"]["pv_investigated"]]
    x = b.copy()
    x.push(inv)
    swing = _pv_swing(x, pv, b.turn)
    tags = (["tactical"] if swing >= 2 or b.is_capture(inv) and swing >= 1 else []) + (["endgame"] if is_endgame(b) else [])
    what = "mixed" if len(tags) > 1 else (tags[0] if tags else "positional")
    lesson = rec["d1"]["lesson"]
    why = {"evaluation": "evaluation", "none": "none"}.get(lesson, "search")
    return {"what": what, "why": why, "lesson": lesson}


# ---------------------------------------------------------------------------------- split

def assign_splits(recs: list[dict], salt: str = "ideas-v1", heldout: float = 0.2) -> dict:
    """Group records that must not be split: same game, same opening (book position), same
    exact position, or same pawn structure + material. Union-find over those keys; each
    group goes wholly to `heldout` (clean evaluation set, never trained on) or `train`, by
    a salted hash of its smallest key. Returns counts."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    for r in recs:
        p = r["provenance"]
        keys = [f"game:{p.get('game_id')}", f"opening:{p.get('opening')}", f"pos:{r['position']['fen_key']}",
                f"sig:{r['position']['signature']}"]
        for k in keys[1:]:
            union(keys[0], k)
    groups = {}
    for r in recs:
        root = find(f"game:{r['provenance'].get('game_id')}")
        groups.setdefault(root, []).append(r)
    for root, rs in groups.items():
        h = int(hashlib.sha256(f"{salt}|{root}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        for r in rs:
            r["split"] = "heldout" if h < heldout else "train"
            r["group"] = hashlib.sha1(root.encode()).hexdigest()[:12]
    return {"groups": len(groups), "heldout": sum(r["split"] == "heldout" for r in recs),
            "train": sum(r["split"] == "train" for r in recs)}


# ---------------------------------------------------------------------------------- tasks

def tasks_from_diagnosis(diag_path: str, league_home: str, engines: Engines, opp_choices: int = OPP_CHOICES_PER_GAME,
                         max_games: int = 0) -> list[Task]:
    d = json.load(open(diag_path))
    out = []
    by_run = {}
    used = 0
    for g in d["games"]:
        if g.get("turn") is None or not g.get("diagnosis"):
            continue
        used += 1
        if max_games and used > max_games:
            break
        by_run.setdefault((g["run"], g.get("opponent")), []).append(g)
    for (run_rel, _), games in by_run.items():
        rd = _run_dir(league_home, run_rel, games[0], (d.get("args") or {}).get("ours"))
        man = json.load(open(os.path.join(rd, "manifest.json")))["config"]
        cand_desc = man["candidate"]
        exact = "nodes" in cand_desc["limit"] and int(cand_desc["options"].get("Threads", 1)) == 1
        nodes = None
        if not exact:
            from challenger.analyse import _median_nodes
            nodes = _median_nodes(os.path.join(rd, "games.pgn")).get(cand_desc["name"])
        cand = from_manifest(cand_desc, nodes)
        pgns = {}
        with open(os.path.join(rd, "games.pgn")) as f:
            while (pg := chess.pgn.read_game(f)) is not None:
                side_white = pg.headers["White"] == cand_desc["name"]
                pgns.setdefault((int(pg.headers.get("Round", "0").split(".")[0]), side_white), []).append(pg)
        lg = json.load(open(os.path.join(rd, "manifest.json"))).get("league", {})
        for g in games:
            side = g["side"] == "white"
            pgn = None
            for pg in pgns.get((g["round"], side), []):      # the game whose turn position matches
                bb = pg.board()
                for mv in list(pg.mainline_moves())[:g["turn"]]:
                    bb.push(mv)
                if bb.fen() == g["fen"]:
                    pgn = str(pg)
                    break
            if pgn is None:
                continue
            gid = f"{rd.split('/runs/', 1)[-1]}#r{g['round']}{'w' if side else 'b'}"
            opening = fen_key(chess.pgn.read_game(io.StringIO(pgn)).board().fen())
            meta = {"run": rd.split("/runs/", 1)[-1], "round": g["round"], "game_id": gid, "opening": opening,
                    "our_engine": cand_desc["name"], "opponent": man["opponent"]["name"],
                    "opponent_family": (lg.get("b_info") or {}).get("family"), "condition": lg.get("condition"),
                    "oset": man["openings"]["set"], "seed": man["openings"]["seed"], "role": man["openings"]["role"],
                    "result": g["result"], "replay": "exact" if exact else "approx"}
            dg = g["diagnosis"]
            e1 = {"what": dg["what"], "cause": dg["cause"], "why": dg["why"], "search_kind": dg.get("search_kind"),
                  "verified": g.get("verified"), "turn_loss": g.get("turn_loss")}
            if g.get("judge_move") and g["judge_move"] != g["played"]:
                out.append(Task("our_turn", pgn, g["turn"], side, g["judge_move"], g["played"], meta, cand, exact,
                                engines, e1))
            if opp_choices:
                out += _opponent_choice_tasks(pgn, g["turn"], side, meta, cand, exact, engines, int(opp_choices))
    return out


def _opponent_choice_tasks(pgn, turn, side, meta, cand, exact, engines, limit: int = OPP_CHOICES_PER_GAME) -> list[Task]:
    """Opponent moves in the plies before our turn where our engine (fresh, match budget,
    playing the opponent's side) would have played something else."""
    g = chess.pgn.read_game(io.StringIO(pgn))
    moves = list(g.mainline_moves())
    b = g.board()
    plies = []
    for i, mv in enumerate(moves[:turn + 1]):
        if b.turn != side and i >= turn - OPP_WINDOW:
            plies.append((i, b.copy(), mv))
        b.push(mv)
    out = []
    e = cand.open()
    try:
        for i, bb, mv in reversed(plies):
            r = e.play(bb, cand.limit_obj(), game=object())
            if r.move != mv:
                out.append(Task("opponent_choice", pgn, i, not side, mv.uci(), r.move.uci(), meta, cand, exact,
                                engines))
            if len(out) >= limit:
                break
    finally:
        e.quit()
    return out


def _run_dir(home: str, run_rel: str, g: dict, ours: str | None = None) -> str:
    # the diagnosis stores the run's basename; find the league run with that set-seed, that
    # opponent (name carries the condition) and our engine
    for root, dirs, files in os.walk(os.path.join(home, "runs")):
        if os.path.basename(root) == run_rel and "manifest.json" in files:
            man = json.load(open(os.path.join(root, "manifest.json")))["config"]
            if man["opponent"]["name"] == g.get("opponent") and (
                    not ours or man["candidate"]["name"].split("@")[0] in ours.split(",")):
                return root
    raise FileNotFoundError(run_rel)


def build(tasks: list[Task], out_path: str, workers: int = 1) -> dict:
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            recs = list(ex.map(build_record, tasks))
    else:
        recs = [build_record(t) for t in tasks]
    split = assign_splits(recs)
    with open(out_path, "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    return summarise(recs) | {"split": split}


def summarise(recs: list[dict]) -> dict:
    from collections import Counter
    c = Counter
    return {"records": len(recs), "kind": dict(c(r["kind"] for r in recs)),
            "confidence": dict(c(r["confidence"] for r in recs)),
            "reasons": dict(c(x for r in recs for x in r.get("reasons", []))),
            "labels": sum(r.get("label") is not None for r in recs),
            "lesson_A_B": dict(c(r["d1"]["lesson"] for r in recs if r.get("d1") and r["confidence"] in ("A", "B"))),
            "d1_status": dict(c(r["d1"]["status"] for r in recs if r.get("d1"))),
            "what_A_B": dict(c(r["classification"]["what"] for r in recs
                               if r.get("classification") and r["confidence"] in ("A", "B"))),
            "confidence_by_kind": {k: dict(c(r["confidence"] for r in recs if r["kind"] == k))
                                   for k in ("our_turn", "opponent_choice")},
            "labels_by_lesson": dict(c(r["label"]["lesson"] for r in recs if r.get("label"))),
            "labels_by_family": dict(c(r["provenance"].get("opponent_family") for r in recs if r.get("label"))),
            "replay_exact_match": dict(c(str((r["d1"].get("replay") or {}).get("matches_game"))
                                         for r in recs if r.get("d1") and r["kind"] == "our_turn"))}


def merge(paths: list[str], out_path: str) -> dict:
    """Join library files and re-assign splits over the union, so groups that span files
    (same opening, position or signature) never straddle train and heldout."""
    from collections import Counter
    recs = [json.loads(l) for p in paths for l in open(p)]
    split = assign_splits(recs)
    with open(out_path, "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    lab = [r for r in recs if r.get("label")]
    return summarise(recs) | {"split": split,
                              "heldout_groups": len({r["group"] for r in recs if r["split"] == "heldout"}),
                              "labels_split_lesson": {sp: dict(Counter(r["label"]["lesson"] for r in lab if r["split"] == sp))
                                                      for sp in ("train", "heldout")}}
