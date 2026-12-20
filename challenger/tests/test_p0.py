import os
import subprocess

import chess
import pytest

from challenger import analyse as an
from challenger.engines import Engine, load_candidates

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_endgame_label():
    assert an.is_endgame(chess.Board("4k3/pppp4/8/8/8/8/PPPP4/R3K3 w - - 0 40"))        # 11 pieces
    assert not an.is_endgame(chess.Board())
    # no queens, 2 minor/major pieces each, many pawns
    assert an.is_endgame(chess.Board("r3kb2/pppppppp/8/8/8/8/PPPPPPPP/R3KB2 w - - 0 30"))
    # a queen on the board and more than 12 pieces
    assert not an.is_endgame(chess.Board("3qk3/pppppppp/8/8/8/8/PPPPPPPP/3QK3 w - - 0 30"))


def _rec(turn=20, loss=250, vloss=260):
    return {"turn": turn, "turn_loss": loss, "verify_loss": vloss}


def test_opening_blunder_and_time_labels():
    b = chess.Board()
    labs, _ = an.labels(_rec(turn=9), b, {}, None)
    assert "opening" in labs and "blunder" in labs and "time" not in labs
    labs, _ = an.labels(_rec(turn=10, vloss=150), b, {}, None)          # second judge does not confirm 200
    assert labs == []
    labs, _ = an.labels(_rec(turn=20, loss=250, vloss=None), b, {}, None)  # no second judge, no blunder
    assert "blunder" not in labs
    # clock: 10+0.1; candidate moves at even plies, 0.2 s each, then 1.0 s at the turn (>= 3x median)
    think = {i: 0.2 for i in range(0, 20, 2)}
    think[20] = 1.0
    labs, info = an.labels(_rec(turn=20, loss=60, vloss=60), b, think, "10+0.1")
    assert labs == ["time"] and info["median_think"] == 0.2
    # nearly out of clock: 9.5 s used before the turn on a 10 s base
    think = {0: 9.5, 2: 0.1, 4: 0.1}
    labs, info = an.labels(_rec(turn=4, loss=60, vloss=60), b, think, "10+0")
    assert "time" in labs and info["clock_left"] < 1.0
    # node-limited games never get a time label
    assert "time" not in an.labels(_rec(turn=4, loss=60, vloss=60), b, think, None)[0]


def test_wilson_interval():
    lo, hi = an.wilson(5, 10)
    assert lo < 0.5 < hi and 0.2 < lo < 0.25
    assert an.wilson(0, 0) == (0.0, 1.0)


def test_env_launcher(tmp_path):
    e = Engine("x y", "/bin/sh", args=("-c", "echo $CHESSLAB_NET"), env=(("CHESSLAB_NET", "small"),))
    w = e.launcher(str(tmp_path))
    assert w.cmd.endswith(".sh") and w.env == e.env
    out = subprocess.run([w.cmd, "-c", 'echo "$CHESSLAB_NET"'], capture_output=True, text=True).stdout
    assert out.strip() == "small"
    assert Engine("n", "/bin/true").launcher(str(tmp_path)).cmd == "/bin/true"
    assert e.describe()["env"] == {"CHESSLAB_NET": "small"}


def test_challenger_candidates(tmp_path, monkeypatch):
    net = tmp_path / "d1.nnue"
    net.write_bytes(b"not a real net")
    sf = tmp_path / "sf"
    sf.write_text("#!/bin/sh\n")
    for k, v in {"CHESSLAB_SF": str(sf), "CHESSLAB_NETS": str(tmp_path), "CHALLENGER_D1": str(net),
                 "CHALLENGER_HOME": str(tmp_path)}.items():
        monkeypatch.setenv(k, v)
    c = load_candidates(os.path.join(HERE, "candidates.challenger.toml"))
    assert set(c) == {"k0-small", "d1-small", "d1-dropin", "sf18-stock"}
    assert c["d1-small"].env == {"CHESSLAB_NET": "small"} and c["d1-dropin"].env == {}
    assert c["d1-small"].options["EvalFileSmall"] == str(net) == c["d1-dropin"].options["EvalFileSmall"]
    assert "EvalFileSmall" not in c["sf18-stock"].options
    assert not any(x.standin for x in c.values())
    e = c["d1-small"].engine({"nodes": 20000})
    assert dict(e.files)["EvalFileSmall"] == __import__("hashlib").sha256(b"not a real net").hexdigest()
    monkeypatch.delenv("CHALLENGER_D1")
    with pytest.raises(ValueError, match="not set"):
        load_candidates(os.path.join(HERE, "candidates.challenger.toml"))
