import os

import pytest
from evolution_core.experiments.heldout import AccessLog, FinalManifest, Grant, HeldoutAccessError, SeedPlan

from challenger import openings



def _book(tmp, name, fens):
    p = tmp / name
    p.write_text("".join(" ".join(f.split()[:4]) + " ;\n" for f in fens))
    return p


def _cfg(sets):
    return {"openings": {"salt": "t", "split": {"search": 0.5, "dev": 0.2, "dev_heldout": 0.2, "final": 0.1},
                         "sets": {k: {"file": v} for k, v in sets.items()}}}



def test_role_is_a_function_of_the_position_only():
    f = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    split = {"search": 0.7, "dev": 0.15, "dev_heldout": 0.1, "final": 0.05}
    r = openings.role_of(f, "s", split)
    # move counters do not change the key, so not the role
    assert openings.role_of(f.replace(" 0 1", " 3 9"), "s", split) == r
    assert openings.opening_id(f) == openings.opening_id(f.replace(" 0 1", " 3 9"))


def test_split_proportions_roughly_right():
    split = {"search": 0.7, "dev": 0.15, "dev_heldout": 0.1, "final": 0.05}
    n = 20000
    roles = [openings.role_of(f"pos{i} w - -", "s", split) for i in range(n)]
    for r, p in split.items():
        assert abs(roles.count(r) / n - p) < 0.02


def _real_fens():
    import chess
    out, b = [], chess.Board()
    import random
    rng = random.Random(1)
    seen = set()
    while len(out) < 300:
        b = chess.Board()
        for _ in range(6):
            b.push(rng.choice(list(b.legal_moves)))
        k = " ".join(b.fen().split()[:4])
        if k not in seen:
            seen.add(k)
            out.append(b.fen())
    return out


def test_no_leakage_between_sets_and_grants(tmp_path):
    fens = _real_fens()
    books = tmp_path / "books"
    books.mkdir()
    _book(books, "a.epd", fens[:200])
    _book(books, "b.epd", fens[100:])          # 100 positions shared with a
    man = openings.build(_cfg({"a": "a.epd", "b": "b.epd"}), str(books), str(tmp_path / "pools"))
    roles = {}
    for s in ("a", "b"):
        for r in openings.ROLE_ORDER:
            for line in open(tmp_path / "pools" / s / f"{r}.epd"):
                k = openings.key(line)
                assert roles.setdefault(k, r) == r, "a shared position got two roles"
    assert man["sets"]["a"]["unique"] == 200

    fm = FinalManifest("t", (9001,), (), (), 1)
    plan = SeedPlan([1], [2], [3], fm)
    log = AccessLog(str(tmp_path / "log.jsonl"))
    pools = openings.Pools(str(tmp_path / "pools"), plan, log)
    n_dev = man["sets"]["a"]["roles"]["dev"]["count"]
    s1 = pools.sample("a", "dev", min(5, n_dev), 2)
    assert s1 == pools.sample("a", "dev", min(5, n_dev), 2)     # reproducible
    with pytest.raises(HeldoutAccessError):
        pools.sample("a", "dev", 1, 1)                          # search seed on dev
    with pytest.raises(HeldoutAccessError):
        pools.sample("a", "dev_heldout", 1, 3)                  # no grant
    g = Grant("t", frozenset({"dev_heldout"}), "test")
    assert len(pools.sample("a", "dev_heldout", 1, 3, grant=g, candidate="c")) == 1
    assert log.records()[-1]["role"] == "dev_heldout"
    gf = Grant("t", frozenset({"final"}), "confirm", fm.digest)
    pools.sample("a", "final", 1, 9001, grant=gf, candidate="c")
    pools.sample("b", "final", 1, 9001, grant=gf, candidate="c")   # same run, other set: same use
    assert sum(r["role"] == "final" for r in log.records()) == 1
    again = openings.Pools(str(tmp_path / "pools"), plan, log)     # a new run is a new use
    with pytest.raises(HeldoutAccessError):
        again.sample("a", "final", 1, 9001, grant=gf, candidate="c")
    assert log.verify() == []


def test_tampered_pool_refused(tmp_path):
    fens = _real_fens()[:50]
    (tmp_path / "books").mkdir()
    _book(tmp_path / "books", "a.epd", fens)
    openings.build(_cfg({"a": "a.epd"}), str(tmp_path / "books"), str(tmp_path / "pools"))
    p = tmp_path / "pools" / "a" / "search.epd"
    p.write_text(p.read_text() + "8/8/8/8/8/8/8/K6k w - - 0 1\n")
    pools = openings.Pools(str(tmp_path / "pools"), SeedPlan([1], [2], [3]), None)
    with pytest.raises(HeldoutAccessError):
        pools.sample("a", "search", 1, 1)
