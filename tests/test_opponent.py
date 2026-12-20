"""Unit tests for the opponent-intelligence model (no engine needed)."""

import numpy as np

from opponent.collect import sample_openings
from opponent.configs import HELD_OUT, LIBRARY, SIMULATORS
from opponent.model import FEATURES, MoveModel, featurise, posterior


def _rec(move="e2e4", sims=None):
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    import chess
    legal = [m.uci() for m in chess.Board(fen).legal_moves]
    ref = {str(b): {"e2e4": 40, "d2d4": 35, "g1f3": 30} for b in (1000, 16000, 128000)}
    return {"fen": fen, "legal": legal, "move": move, "ref": ref,
            "sims": sims or {s.name: "e2e4" for s in SIMULATORS}}


def test_featurise_shapes_and_values():
    X, y, legal = featurise(_rec("d2d4"))
    assert X.shape == (20, len(FEATURES))
    assert legal[y] == "d2d4"
    i = legal.index("e2e4")
    row = dict(zip(FEATURES, X[i]))
    assert row["loss_1000"] == 0 and row["top_1000"] == 1 and row["unlisted_1000"] == 0
    j = legal.index("a2a3")
    assert dict(zip(FEATURES, X[j]))["unlisted_128000"] == 1
    assert dict(zip(FEATURES, X[legal.index("d2d4")]))["pawn"] == 1


def test_model_learns_simulator_agreement():
    rng = np.random.default_rng(0)
    data = []
    for _ in range(200):
        X = rng.normal(size=(10, len(FEATURES)))
        k = FEATURES.index("sim_sf18-n16k")
        X[:, k] = 0
        y = int(rng.integers(10))
        X[y, k] = 1
        data.append((X, y))
    m = MoveModel(l2=0.1).fit(data)
    assert m.w[FEATURES.index("sim_sf18-n16k")] > 2


def test_posterior_tempering():
    L = np.array([-10.0, -12.0])
    assert posterior(L, 1)[0] > posterior(L, 4)[0] > 0.5
    assert abs(posterior(L, 1).sum() - 1) < 1e-12


def test_library_and_held_out_disjoint():
    lib = {o.name for o in LIBRARY}
    assert not lib & {o.name for o in HELD_OUT}
    assert all(s.name in lib for s in SIMULATORS)


def test_openings_seeded(tmp_path):
    p = tmp_path / "b.epd"
    p.write_text("".join(f"8/8/8/8/8/8/8/K6k w - - {i} 1\n" for i in range(40)))
    a = sample_openings(5, 7, str(p))
    assert a == sample_openings(5, 7, str(p)) and len(set(a)) == 5
