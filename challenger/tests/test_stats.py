import math

import pytest

from challenger import stats


def test_matches_fastchess_nelo():
    # fastchess printed for ptnml [0,0,0,1,1]: nElo 737.02 +/- 340.48
    r = stats.pentanomial([1.5, 2.0])
    assert r.nelo == pytest.approx(737.02, abs=0.01)
    assert r.nelo_err == pytest.approx(340.48, abs=0.01)
    assert r.score == pytest.approx(0.875)


def test_elo_ci_symmetric_case():
    r = stats.pentanomial([1.0] * 50 + [0.5] * 10 + [1.5] * 10)
    assert r.elo == pytest.approx(0.0)
    assert r.elo_lo < 0 < r.elo_hi
    assert r.elo_lo == pytest.approx(-r.elo_hi)
    assert r.ptnml == (0, 10, 50, 10, 0)


def test_extremes_are_infinite_not_crash():
    r = stats.pentanomial([0.0] * 5)
    assert r.elo == -math.inf and r.as_dict()["elo"] == "-inf"


def test_rejects_non_pair_scores():
    with pytest.raises(ValueError):
        stats.ptnml([0.3])


def test_paired_diff_sign_and_interval():
    a = [1.0, 1.0, 0.5, 1.5] * 20
    b = [1.5, 1.0, 1.0, 1.5] * 20
    d = stats.paired_diff(a, b)
    assert d.diff > 0 and d.lo > 0 and d.elo_diff > 0 and d.elo_lo > 0


def test_score_elo_roundtrip():
    for e in (-300, -50, 0, 75, 400):
        assert stats.elo_from_score(stats.score_from_elo(e)) == pytest.approx(e)


def test_zero_variance_gets_a_real_interval():
    r = stats.pentanomial([1.0])
    assert r.elo == 0 and r.elo_lo < -50 and r.elo_hi > 50
    r = stats.pentanomial([1.5] * 3)
    assert r.elo_lo < r.elo < r.elo_hi
