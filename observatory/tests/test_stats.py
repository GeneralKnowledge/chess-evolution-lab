import math

import pytest

from observatory import stats


def test_pentanomial_matches_chess_lab_numbers():
    # site/results.json @ c53ab4e: K2 small, reference-side counts [8, 20, 44, 19, 9] -> -1.737 +/- 35.34
    e = stats.pentanomial(stats.flip([8, 20, 44, 19, 9]))
    assert e.elo == pytest.approx(-1.7372, abs=1e-3)
    assert e.err == pytest.approx(35.3409, abs=1e-3)
    # U1 re-check, 400 pairs: -35.74 +/- 19.20
    u = stats.pentanomial(stats.flip([31, 59, 171, 75, 64]))
    assert u.elo == pytest.approx(-35.7377, abs=1e-3)
    assert u.err == pytest.approx(19.2019, abs=1e-3)


def test_zero_variance_has_no_interval():
    e = stats.pentanomial([0, 0, 100, 0, 0])
    assert e.elo == 0 and math.isinf(e.err)


def test_holm_and_bh():
    h = stats.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert h["a"]["reject"] and not h["c"]["reject"] and not h["b"]["reject"]
    assert h["a"]["p_adj"] == pytest.approx(0.03)
    assert h["c"]["p_adj"] == pytest.approx(0.06)
    assert h["b"]["p_adj"] == pytest.approx(0.06)   # monotone
    bh = stats.benjamini_hochberg({"a": 0.01, "b": 0.04, "c": 0.03})
    assert all(v["reject"] for v in bh.values())


def test_tost():
    assert stats.tost(2.0, 4.0, 15).equivalent
    assert not stats.tost(2.0, 10.0, 15).equivalent          # 90% CI too wide
    t = stats.tost(-30.0, 5.0, 15)
    assert not t.equivalent and not t.non_inferior
    assert stats.tost(-5.0, 5.0, 15).non_inferior


def test_chi2_sf():
    assert stats.chi2_sf(3.841458820694124, 1) == pytest.approx(0.05, abs=1e-6)
    assert stats.chi2_sf(5.991464547107979, 2) == pytest.approx(0.05, abs=1e-6)


def test_seed_consistency_flags_disagreement():
    agree = stats.seed_consistency({1: stats.from_summary(-50, 20), 2: stats.from_summary(-45, 20)})
    assert agree.same_sign and agree.p > 0.5
    split = stats.seed_consistency({1: stats.from_summary(-100, 15), 2: stats.from_summary(20, 15)})
    assert not split.same_sign and split.p < 0.01


def test_paired_diff_is_tighter_than_unpaired_when_correlated():
    import random
    rng = random.Random(1)
    a, b = {}, {}
    for i in range(400):
        base = rng.choice([0, 0.25, 0.5, 0.5, 0.75, 1])     # opening imbalance shared by both
        a[i] = base
        b[i] = min(1, base + rng.choice([0, 0, 0.25]))      # b slightly better on the same openings
    pd = stats.paired_diff(a, b)
    ua = stats.from_summary(stats.elo_from_score(sum(a.values()) / 400), 30)
    ub = stats.from_summary(stats.elo_from_score(sum(b.values()) / 400), 30)
    assert pd.paired and pd.diff > 0 and pd.se < stats.unpaired_diff(ua, ub).se


def test_pairs_needed():
    assert 900 < stats.pairs_needed(12) < 1000
