"""Offline tests: no engines are started."""

import chess

from league import diagnose, roster, schedule, standings


def _cfg():
    return roster.load()


def test_roster_parses_and_every_engine_has_one_source():
    es = roster.entries(_cfg())
    assert {"sf18", "ethereal14", "lc0-t1", "maia1900", "k0-small", "d1-small"} <= set(es)
    assert es["sf18"].node_unit == "stockfish-ab"
    assert es["lc0-t1"].unit_class == "nn-playout"
    assert es["ethereal14"].unit_class == "ab"
    assert es["maia1100"].native == {"nodes": 1}
    assert [e.id for e in es.values() if e.ours][:2] == ["k0-small", "d1-small"]


def test_both_conditions_are_configured():
    c = _cfg()["conditions"]
    assert c["equal_nodes"]["levels"] and c["equal_time"]["levels"]


def test_scale_tc_slower_machine_gets_more_time():
    assert roster.scale_tc("5+0.05", 500_000, 1_000_000) == "10+0.1"
    assert roster.scale_tc("5+0.05", 1_000_000, 1_000_000) == "5+0.05"


def test_cost_guard_is_reported_not_dropped():
    es = roster.entries(_cfg())
    assert roster.runnable(es["lc0-t1"], "equal_nodes", 16384).startswith("cost")
    assert roster.runnable(es["lc0-t1"], "equal_nodes", 64) is None
    assert roster.runnable(es["sf18"], "native", None) == "no native limit declared"


class _R:
    def __init__(self):
        self.entries = roster.entries(_cfg())


def test_plan_covers_both_conditions_and_keeps_skips():
    r = _R()
    todo = schedule.plan(r, [("d1-small", "lc0-t1"), ("d1-small", "maia1900")], ["equal_nodes", "equal_time", "native"],
                         {"equal_nodes": [64, 16384], "equal_time": ["5+0.05"]}, ["uho"], [830001], 4)
    got = {(p.b, p.condition, p.tag, bool(p.skip)) for p in todo}
    assert ("lc0-t1", "equal_nodes", "n64", False) in got
    assert ("lc0-t1", "equal_nodes", "n16384", True) in got          # cost guard, kept as a hole
    assert ("lc0-t1", "equal_time", "tc5+0.05", False) in got
    assert not any(b == "lc0-t1" and c == "native" for b, c, _, _ in got)   # neither declares native
    assert ("maia1900", "native", "native", False) in got
    assert all(p.rel().count("/") == 3 for p in todo)


def test_speed_gap():
    n = {"elo": -100.0, "elo_lo": -140.0, "elo_hi": -60.0}
    t = {"elo": 0.0, "elo_lo": -40.0, "elo_hi": 40.0}
    g = standings.speed_gap(n, t)
    assert round(g["gap"]) == 100 and g["lo"] < 100 < g["hi"]
    assert standings.speed_gap({"elo": "-inf", "elo_lo": "-inf", "elo_hi": -300.0}, t)["gap"] is None


def test_settle_counts_recapture():
    b = chess.Board("2kr1b1r/pp3pp1/1np2nq1/3pp2p/1P2P3/PBN2Q1P/2PP1PP1/1RB1K2R w K - 0 1")
    b.push_uci("f3f5")                     # queen to f5: Qxf5 exf5 is an even trade
    assert diagnose._pv_swing(b, [chess.Move.from_uci("g6f5")], chess.BLACK) == 0
    b = chess.Board("4k3/8/8/3q4/8/8/3R4/4K3 w - - 0 1")
    assert diagnose._pv_swing(b, [chess.Move.from_uci("d2d5")], chess.WHITE) == 9


def test_motifs_fork_and_hanging():
    # knight d5-c7+ hits king e8 and rook a8
    m = diagnose.motifs(chess.Board("r3k3/7p/8/3N4/8/8/8/4K3 b - - 0 1"), chess.Move.from_uci("h7h6"),
                        [chess.Move.from_uci("d5c7")], chess.BLACK, False)
    assert "fork" in m
    # a knight move that hits only one piece is not a fork
    m = diagnose.motifs(chess.Board("r3k3/7p/8/3N4/8/8/8/4K3 b - - 0 1"), chess.Move.from_uci("h7h6"),
                        [chess.Move.from_uci("d5b6")], chess.BLACK, False)
    assert "fork" not in m
    # the rook steps onto a square a pawn attacks
    m = diagnose.motifs(chess.Board("4k3/r7/8/8/8/1P6/8/4K3 b - - 0 1"), chess.Move.from_uci("a7a4"), [],
                        chess.BLACK, False)
    assert "hanging_piece" in m


def test_motif_pin():
    # the king steps behind its knight on the e-file and the rook pins it
    m = diagnose.motifs(chess.Board("4k3/8/4n3/8/8/8/8/R5K1 b - - 0 1"), chess.Move.from_uci("e8e7"),
                        [chess.Move.from_uci("a1e1")], chess.BLACK, False)
    assert "pin" in m
    m = diagnose.motifs(chess.Board("4k3/8/4n3/8/8/8/8/R5K1 b - - 0 1"), chess.Move.from_uci("e8d7"),
                        [chess.Move.from_uci("a1e1")], chess.BLACK, False)
    assert "pin" not in m


def test_pawn_features():
    b = chess.Board("4k3/8/8/8/8/2P5/2P5/4K3 w - - 0 1")
    f = diagnose.pawn_features(b, chess.WHITE)
    assert f["doubled"] == 1 and f["isolated"] == 2 and f["passed"] == 2


def test_summary_shares():
    recs = [{"diagnosis": {"what": ["tactical"], "why": ["search"], "cause": "search", "search_kind": ["selection"],
                           "tactic": {"motifs": ["fork"]}, "search_probe": {"knows_at_1x": True, "reproduced": True}},
             "verified": True, "opponent": "x"},
            {"diagnosis": {"what": ["positional"], "why": ["evaluation", "time"], "cause": "evaluation",
                           "tactic": {"motifs": []}, "search_probe": {"knows_at_1x": False, "reproduced": False}},
             "verified": False, "opponent": "x"}]
    s = diagnose.summarise(recs)
    assert s["cause"]["search"]["n"] == 1 and s["cause"]["evaluation"]["n"] == 1
    assert s["why_extra"]["time"]["n"] == 1 and s["motifs"] == {"fork": 1}
    assert s["not_reproduced"]["n"] == 1
    assert "evaluation" in diagnose.report_md(s, [])


# ---- E3 ideas/1 contract

from league import ideas


def _ev(deep, *confirm):
    ev = {"deep": {"ours": deep[0], "investigated": deep[1], "margin": deep[1] - deep[0],
                   "es_margin": ideas.es_margin(deep[1], deep[0])}}
    for i, (o, x) in enumerate(confirm):
        ev[f"confirm:e{i}"] = {"ours": o, "investigated": x, "margin": x - o}
    return ev


def test_confidence_levels():
    assert ideas.confidence(_ev((0, 80), (0, 60), (0, 40)))[0] == "A"
    assert ideas.confidence(_ev((0, 80), (0, 60), (0, 0)))[0] == "B"
    lvl, why = ideas.confidence(_ev((0, 80), (0, 60), (0, -50)))
    assert lvl == "C" and "confirmer_prefers_ours" in why
    lvl, why = ideas.confidence(_ev((0, 20), (0, 60), (0, 60)))
    assert lvl == "C" and "margin_too_small" in why          # small gaps are never labels
    lvl, why = ideas.confidence(_ev((50, 0), (0, 60)))
    assert lvl == "R" and "deep_prefers_ours" in why
    lvl, why = ideas.confidence(_ev((700, 800), (700, 800)))
    assert lvl == "R" and "already_decided" in why           # both moves win anyway
    assert ideas.confidence({**_ev((0, 80)), "tablebase": {"margin": 0}})[0] == "R"
    assert ideas.confidence({**_ev((50, 0)), "tablebase": {"margin": 1000}})[0] == "A"


def test_expected_score_margin_shrinks_when_decided():
    assert ideas.es_margin(60, 0) > 0.1
    assert ideas.es_margin(710, 650) < ideas.DEEP_ES


def _rec(game, opening, fen_key, sig):
    return {"provenance": {"game_id": game, "opening": opening}, "position": {"fen_key": fen_key, "signature": sig}}


def test_splits_keep_groups_together():
    recs = [_rec("g1", "o1", "p1", "s1"), _rec("g1", "o1", "p2", "s2"),      # same game
            _rec("g2", "o1", "p3", "s3"),                                   # same opening as g1
            _rec("g3", "o3", "p1", "s4"),                                   # same position as g1
            _rec("g4", "o4", "p9", "s2")]                                   # same structure as g1
    recs += [_rec(f"x{i}", f"ox{i}", f"px{i}", f"sx{i}") for i in range(200)]
    s = ideas.assign_splits(recs)
    assert len({r["split"] for r in recs[:5]}) == 1 and len({r["group"] for r in recs[:5]}) == 1
    assert s["groups"] == 201 and 0.1 < s["heldout"] / len(recs) < 0.3
    again = [dict(r) for r in recs]
    ideas.assign_splits(again)
    assert [r["split"] for r in again] == [r["split"] for r in recs]    # deterministic


def test_equal_time_sets_the_same_move_overhead_for_everyone():
    es = roster.entries(_cfg())
    assert es["lc0-t1"].overhead_option == "MoveOverheadMs" and es["maia1900"].overhead_option == "MoveOverheadMs"
    assert es["ethereal14"].overhead_option == "MoveOverhead" and es["sf18"].overhead_option == "Move Overhead"
    assert _cfg()["conditions"]["equal_time"]["move_overhead_ms"] == 10


def test_experiment_budget_and_items():
    from league import train_search as ts
    rec = {"split": "train", "kind": "our_turn", "confidence": "A",
           "position": {"fen": "8/8/8/8/8/8/8/K6k w - - 0 1"}, "moves": {"ours": "a1a2", "investigated": "a1b1"},
           "provenance": {"our_engine": "d1-small@native-n256"},
           "label": {"lesson": "search_budget", "best_move": "a1b1"}}
    assert ts.budget(rec) == 256
    assert ts.budget({"provenance": {"our_engine": "d1-small@tc5+0.05"}}) == 2048
    its = ts.items([rec], "train")
    assert its == [{"fen": rec["position"]["fen"], "move": "a1b1", "nodes": 256, "kind": "target",
                    "lesson": "search_budget"}]
    assert ts.items([rec], "heldout") == []
    rec2 = dict(rec, label=None, confidence="C", split="heldout")
    assert ts.tier_items([rec2])[0]["kind"] == "calibration"


def test_experiment_raw_target_sign():
    import chess
    from league.train_eval_data import raw_target
    b = chess.Board()
    assert raw_target(100, b) > 0 > raw_target(-100, b)
    assert raw_target(5000, b) == raw_target(2000, b)
