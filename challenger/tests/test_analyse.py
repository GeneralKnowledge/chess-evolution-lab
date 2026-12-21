import os

import chess
import pytest

from challenger import analyse as an
from challenger.competitions import MixedRuns, standin_status

HOME = os.environ.get("CHALLENGER_HOME", os.path.expanduser("~/challenger-work"))
SF = {v: os.path.join(HOME, "stockfish", v, "stockfish") for v in ("sf_18", "sf_17.1")}

BLUNDER = """[Event "t"]
[White "cand"]
[Black "opp"]
[Result "0-1"]

1. e4 {+0.30/10} e5 {-0.30/10} 2. Nf3 {+0.30/10} Nc6 {-0.30/10} 3. Nxe5 {+0.50/10} Nxe5 {+2.50/10} 0-1
"""


def test_said_cp_and_phase():
    assert an.said_cp("+0.25/6 0.003s, n=1572") == 25
    assert an.said_cp("-M3/12") == -(an.MATE - 3)
    assert an.said_cp("book") is None
    assert an.phase(chess.Board()) == "opening"
    assert an.phase(chess.Board("4k3/8/8/8/8/8/4P3/R3K3 w - - 0 40")) == "endgame"


def test_primary_priority():
    r = {"flags": {"conversion": False, "shared": True, "search": True, "eval_error": True}}
    assert an.primary(r) == "shared"
    r["flags"]["conversion"] = True
    assert an.primary(r) == "conversion"


def test_manifest_rebuild_needs_a_fixed_budget():
    d = {"name": "x", "cmd": "/bin/x", "options": {"Hash": 16}, "limit": {"tc": "10+0.1"}}
    with pytest.raises(ValueError):
        an.from_manifest(d)
    assert dict(an.from_manifest(d, 3000).limit) == {"nodes": 3000}
    assert an.UciSpec("x", "x", limit=(("depth", 6),)).limit_obj(4.0).depth == 8


def test_standin_and_real_runs_never_mix(tmp_path):
    import json
    for name, flags in (("s", ["standin"]), ("r", [])):
        os.makedirs(tmp_path / name)
        json.dump({"config": {"candidate": {"flags": flags}}}, open(tmp_path / name / "manifest.json", "w"))
    assert standin_status([str(tmp_path / "s")]) is True
    assert standin_status([str(tmp_path / "r")]) is False
    with pytest.raises(MixedRuns):
        standin_status([str(tmp_path / "s"), str(tmp_path / "r")])


@pytest.mark.skipif(not all(os.path.exists(p) for p in SF.values()), reason="pinned Stockfish not installed")
def test_finds_the_piece_blunder():
    spec = lambda v, n: an.UciSpec(v, SF[v], (), (("Hash", 16), ("Threads", 1)), (("nodes", n),))
    job = an.Job(BLUNDER, "cand", judge=spec("sf_18", 5000), reference=spec("sf_18", 2000),
                 candidate=spec("sf_18", 500), verify=spec("sf_17.1", 5000), deeper=4)
    r = an.analyse_game(job)
    assert r["result"] == "loss" and r["turn"] == 4 and r["played"] == "f3e5"
    assert r["turn_loss"] >= 150 and r["verified"] is True
    assert r["judge_move"] != "f3e5" and r["deep_move"] != "f3e5" and r["flags"]["search"]
    assert r["flags"]["eval_error"]              # it claimed +0.50 and was losing a piece
    assert r["primary"] == "search"
