import json
import os
import shutil
import sys

import pytest

from challenger import losses, match, pgn, promote
from challenger.engines import Engine

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAND = os.path.join(HERE, "challenger", "randmover.py")
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"

PGN = """[Event "x"]
[Round "1"]
[White "cand"]
[Black "opp"]
[Result "0-1"]
[FEN "%s"]
[Termination "normal"]

1. e4 {+0.30/10 0.01s, n=100} e5 {-0.20/10 0.01s, n=100} 2. Qh5 {+0.40/9 0.01s} Nc6 {+0.50/9 0.01s}
3. Bc4 {+0.20/9 0.01s} Nf6 {+1.80/9 0.01s} 4. Qxf7+ {+0.10/9 0.01s} Kxf7 {+9.00/9 0.01s} 0-1

[Event "x"]
[Round "1"]
[White "opp"]
[Black "cand"]
[Result "1/2-1/2"]
[FEN "%s"]
[Termination "normal"]

1. d4 {+0.10/5} d5 {+3.50/5} 2. c4 {+0.00/5} e6 {+0.00/5} 1/2-1/2

""" % (START, START)


def test_pgn_parse_and_pairs(tmp_path):
    p = tmp_path / "g.pgn"
    p.write_text(PGN)
    games = pgn.read(str(p))
    assert len(games) == 2
    g = games[0]
    assert g.round == 1 and g.score_for("cand") == 0.0 and g.score_for("opp") == 1.0
    assert [m for m, _ in g.moves][:3] == ["e4", "e5", "Qh5"]
    ev = g.evals()
    assert ev[0] == (0, True, 30, 10) and ev[1] == (1, False, -20, 10)
    pairs, inc = match.pair_records(games, "cand", [START], {"oset": "s", "role": "dev", "seed": 1,
                                                             "opponent": "opp", "candidate": "cand"})
    assert inc == [] and pairs[0]["pair_score"] == 0.5
    # an opening the games did not start from is an error, not silently accepted
    with pytest.raises(RuntimeError):
        match.pair_records(games, "cand", [E4], {})


def test_triage_finds_turning_point_and_missed_win(tmp_path):
    p = tmp_path / "g.pgn"
    p.write_text(PGN)
    g1, g2 = pgn.read(str(p))
    t = losses.triage_game(g1, "cand")
    assert t["kind"] == "loss"
    assert t["turn_move"] == "Bc4" and t["opp_eval_after"] == 180 and t["hint"] == "eval_disagreement"
    assert t["fen_before"].startswith("r1bqkbnr/pppp1ppp/2n5/4p2Q/4P3")
    t2 = losses.triage_game(g2, "cand")
    assert t2["kind"] == "missed_win"


def test_incomplete_pair_is_excluded(tmp_path):
    p = tmp_path / "g.pgn"
    p.write_text(PGN.replace('[Termination "normal"]', '[Termination "time forfeit"]', 1))
    pairs, inc = match.pair_records(pgn.read(str(p)), "cand", [START], {})
    assert pairs == [] and len(inc) == 1


def test_fastchess_command_has_colour_swap_and_limits():
    c = Engine("c", "/bin/c", limit=(("nodes", 1000),), options=(("Hash", 16), ("Threads", 1)))
    o = Engine("o", "/bin/o", limit=(("movetime", 50),), options=(("UCI_LimitStrength", True),))
    spec = match.MatchSpec(c, o, [START], "s", "dev", 1)
    cmd = match.fastchess_cmd(spec, "fc", "b.epd", "g.pgn")
    s = " ".join(cmd)
    assert "-repeat" in cmd and "-games 2" in s and "order=sequential" in s
    assert "nodes=1000" in s and "st=0.05" in s and "option.UCI_LimitStrength=true" in s
    with pytest.raises(ValueError):
        match.fastchess_cmd(match.MatchSpec(c, c, [START], "s", "dev", 1), "fc", "b", "g")


def _fake_run(d, cand, rows, standin=False):
    os.makedirs(d, exist_ok=True)
    json.dump({"config": {"candidate": {"name": cand, "flags": ["standin"] if standin else []}}},
              open(os.path.join(d, "manifest.json"), "w"))
    with open(os.path.join(d, "pairs.jsonl"), "w") as f:
        for opp, oid, s in rows:
            f.write(json.dumps({"opponent": opp, "oset": "x", "role": "dev", "seed": 1, "opening": oid,
                                "candidate": cand, "pair_score": s, "games": []}) + "\n")
    return d


def test_promotion_gate(tmp_path):
    prot = ["n16k", "sf16"]
    rows_a = [(o, f"{o}{i}", s) for o in prot for i, s in enumerate([1.0, 0.5, 1.0, 1.5] * 25)]
    better = [(o, f"{o}{i}", s) for o in prot for i, s in enumerate([1.5, 1.0, 1.0, 1.5] * 25)]
    worse_one = [(o, f"{o}{i}", (s if o == "n16k" else 0.0)) for o, i_, s in better for i in [int(i_[len(o):])]]
    h2h_win = _fake_run(str(tmp_path / "h2h"), "chal", [("champ", f"h{i}", s) for i, s in enumerate([1.5, 1.0, 2.0, 1.0] * 30)])
    h2h_lose = _fake_run(str(tmp_path / "h2hl"), "chal", [("champ", f"h{i}", s) for i, s in enumerate([0.5, 1.0, 1.0, 1.0] * 30)])
    A = _fake_run(str(tmp_path / "a"), "champ", rows_a)
    B = _fake_run(str(tmp_path / "b"), "chal", better)
    W = _fake_run(str(tmp_path / "w"), "chal", worse_one)
    assert promote.decide([h2h_win], [A], [B], prot)["promote"] is True
    r = promote.decide([h2h_lose], [A], [B], prot)
    assert r["promote"] is False and "h2h" in r["reason"]
    r = promote.decide([h2h_win], [A], [W], prot)
    assert r["promote"] is False
    # unmatched blocks (different openings) are refused, not silently compared
    X = _fake_run(str(tmp_path / "x"), "chal", [(o, f"other{i}", 1.0) for o in prot for i in range(100)])
    with pytest.raises(Exception):
        promote.decide([h2h_win], [A], [X], prot)
    # a stand-in challenger is never promoted, however well it plays
    S = _fake_run(str(tmp_path / "s"), "chal", better, standin=True)
    Hs = _fake_run(str(tmp_path / "hs"), "chal", [("champ", f"h{i}", 2.0) for i in range(50)], standin=True)
    r = promote.decide([Hs], [A], [S], prot)
    assert r["promote"] is False and "stand-in" in r["reason"]


def _fastchess():
    p = os.environ.get("CHALLENGER_FASTCHESS") or os.path.join(
        os.environ.get("CHALLENGER_HOME", os.path.expanduser("~/challenger-work")), "fastchess", "fastchess")
    return p if os.path.exists(p) else None


@pytest.mark.skipif(_fastchess() is None, reason="fastchess not installed (run setup.sh)")
def test_real_match_greedy_vs_random(tmp_path):
    g = Engine("greedy", sys.executable, args=(RAND, "--greedy"), limit=(("depth", 1),))
    r = Engine("random", sys.executable, args=(RAND,), limit=(("depth", 1),))
    ops = [START, E4, "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 1"]
    res = match.run(match.MatchSpec(g, r, ops, "t", "dev", 1), str(tmp_path / "m"), _fastchess())
    pairs = match.load_pairs(str(tmp_path / "m"))
    assert len(pairs) == 3 and res["incomplete_pairs"] == 0
    for p in pairs:
        assert {x["cand_white"] for x in p["games"]} == {True, False}
    man = json.load(open(tmp_path / "m" / "manifest.json"))
    assert man["config"]["openings"]["n"] == 3 and man["hardware"]["logical_cpus"]
    assert res["elo"]["pairs"] == 3
    with pytest.raises(FileExistsError):
        match.run(match.MatchSpec(g, r, ops, "t", "dev", 1), str(tmp_path / "m"), _fastchess())
    s = losses.collect([str(tmp_path / "m")], str(tmp_path / "l"), analyser="echo {cand} {pgn} > {out}/ran.txt")
    if s["games"]:
        assert open(tmp_path / "l" / "analysis" / "ran.txt").read().startswith("greedy ")
