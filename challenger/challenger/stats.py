"""Match statistics: pentanomial Elo with 95% confidence intervals.

Every game is part of a pair (one opening, colours reversed), so the unit of
evidence is the pair score in {0, 0.5, 1, 1.5, 2}. Treating the two games of a pair
as independent understates the error when openings are unbalanced; the pentanomial
model does not (same model as fishtest and fastchess).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict

Z95 = 1.959963984540054
ELO_K = 400.0


def elo_from_score(mu: float) -> float:
    """Logistic Elo of an expected score in (0, 1); +/-inf at the ends."""
    if mu <= 0.0:
        return -math.inf
    if mu >= 1.0:
        return math.inf
    return -ELO_K * math.log10(1.0 / mu - 1.0)


def score_from_elo(elo: float) -> float:
    return 1.0 / (1.0 + 10 ** (-elo / ELO_K))


def ptnml(pair_scores) -> list[int]:
    """Counts of pair scores 0, 0.5, 1, 1.5, 2."""
    out = [0] * 5
    for s in pair_scores:
        i = round(s * 2)
        if not 0 <= i <= 4 or abs(s * 2 - i) > 1e-9:
            raise ValueError(f"pair score {s} is not one of 0, 0.5, 1, 1.5, 2")
        out[i] += 1
    return out


@dataclass(frozen=True)
class EloResult:
    pairs: int
    games: int
    wins: int
    draws: int
    losses: int
    ptnml: tuple
    score: float          # mean score per game, in [0, 1]
    score_lo: float
    score_hi: float
    elo: float
    elo_lo: float
    elo_hi: float
    nelo: float | None    # normalised Elo (score difference / its standard deviation)
    nelo_err: float | None
    los: float | None     # likelihood of superiority (P(true score > 0.5))

    def as_dict(self):
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, float) and math.isinf(v):
                d[k] = "inf" if v > 0 else "-inf"
        d["ptnml"] = list(self.ptnml)
        return d

    def text(self) -> str:
        def f(x):
            return f"{x:+.1f}" if math.isfinite(x) else ("+inf" if x > 0 else "-inf")
        half = (self.elo_hi - self.elo_lo) / 2 if math.isfinite(self.elo_hi - self.elo_lo) else math.inf
        wdl = f"W{self.wins} D{self.draws} L{self.losses}, " if self.wins is not None else ""
        return (f"Elo {f(self.elo)} [95% {f(self.elo_lo)}, {f(self.elo_hi)}] (+/-{half:.1f}), "
                f"score {self.score:.3f}, {self.pairs} pairs, {wdl}ptnml {list(self.ptnml)}")


def pentanomial(pair_scores, wdl=None, z: float = Z95) -> EloResult:
    """Elo and 95% CI from pair scores (candidate's point of view).

    `wdl` (wins, draws, losses) is only carried for reporting."""
    p = ptnml(pair_scores)
    n = sum(p)
    if n == 0:
        raise ValueError("no pairs")
    xs = (0.0, 0.25, 0.5, 0.75, 1.0)
    mu = sum(c * x for c, x in zip(p, xs)) / n
    var = sum(c * (x - mu) ** 2 for c, x in zip(p, xs)) / n
    var_obs = var
    if var == 0.0:
        # No variation observed (tiny samples, or every pair identical): a zero-width
        # interval would be false confidence. Add two pseudo pairs at mu -/+ 0.25 (one
        # pair-result step each way): the mean is unchanged, the interval is honest-ish.
        var = 2 * 0.25 ** 2 / (n + 2)
    se = math.sqrt(var / n)
    lo, hi = max(0.0, mu - z * se), min(1.0, mu + z * se)
    if var_obs > 0:
        # normalised Elo as in fastchess/fishtest: (mu - 0.5) / (sqrt(2) * sigma_pair) * 800 / ln(10)
        c = 800.0 / math.log(10)
        nelo = (mu - 0.5) / (math.sqrt(2) * math.sqrt(var)) * c
        nelo_err = z * c / math.sqrt(2) / math.sqrt(n)
        los = 0.5 * (1 + math.erf((mu - 0.5) / (se * math.sqrt(2))))
    else:
        nelo = nelo_err = None
        los = 1.0 if mu > 0.5 else 0.0 if mu < 0.5 else 0.5
    w, d, l_ = wdl if wdl else (None, None, None)
    return EloResult(n, 2 * n, w, d, l_, tuple(p), mu, lo, hi,
                     elo_from_score(mu), elo_from_score(lo), elo_from_score(hi), nelo, nelo_err, los)


@dataclass(frozen=True)
class PairedDiff:
    """Two candidates on the same blocks (same opponent, opening, colours, seed)."""

    n: int
    diff: float           # mean per-game score difference (b - a), in [-1, 1]
    lo: float
    hi: float
    elo_diff: float       # Elo(b) - Elo(a), measured at the observed level of a
    elo_lo: float
    elo_hi: float

    def as_dict(self):
        return asdict(self)


def paired_diff(a_scores, b_scores, z: float = Z95) -> PairedDiff:
    """Per-block pair scores of a and b (same block order). The interval is a normal
    interval over blocks; the Elo version shifts a's observed score by the bounds."""
    if len(a_scores) != len(b_scores) or not a_scores:
        raise ValueError("need equally many blocks on both sides")
    d = [(b - a) / 2 for a, b in zip(a_scores, b_scores)]
    n = len(d)
    m = sum(d) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1)) if n > 1 else math.inf
    h = z * sd / math.sqrt(n)
    mu_a = sum(a_scores) / (2 * n)
    mu_a = min(max(mu_a, 1e-3), 1 - 1e-3)

    def de(x):
        return elo_from_score(min(max(mu_a + x, 1e-6), 1 - 1e-6)) - elo_from_score(mu_a)
    return PairedDiff(n, m, m - h, m + h, de(m), de(m - h), de(m + h))
