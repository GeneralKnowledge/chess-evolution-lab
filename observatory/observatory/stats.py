"""Statistics for strength comparisons. Standard library only.

Unit of evidence: the *pair* (chess: one opening played twice with colours
reversed; poker: one deal replayed with seats swapped). A pair scores 0, 1/4,
1/2, 3/4 or 1 from the candidate's side (pentanomial). The two games inside a
pair are never treated as independent; pairs are.

All Elo figures are logistic Elo of the candidate against its reference.
`err` everywhere means the half-width of the 95% interval (1.96 x se), the same
convention as fastchess and the chess lab's reports.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

Z95 = 1.959963984540054
Z90 = 1.6448536269514722
XS = (0.0, 0.25, 0.5, 0.75, 1.0)


def elo_from_score(mu: float) -> float:
    if mu <= 0.0:
        return -math.inf
    if mu >= 1.0:
        return math.inf
    return -400.0 * math.log10(1.0 / mu - 1.0)


def score_from_elo(elo: float) -> float:
    return 1.0 / (1.0 + 10 ** (-elo / 400.0))


def norm_sf(z: float) -> float:
    """P(Z > z) for a standard normal."""
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def p_two_sided(z: float) -> float:
    return min(1.0, 2.0 * norm_sf(abs(z)))


@dataclass(frozen=True)
class EloEstimate:
    """Elo of a candidate against a reference, with its 95% interval."""

    elo: float
    lo: float
    hi: float
    pairs: int | None = None
    ptnml: tuple | None = None
    score: float | None = None
    method: str = "pentanomial"

    @property
    def err(self) -> float:
        """Half-width of the 95% interval (symmetric approximation, as reported)."""
        if not (math.isfinite(self.lo) and math.isfinite(self.hi)):
            return math.inf
        return (self.hi - self.lo) / 2.0

    @property
    def se(self) -> float:
        return self.err / Z95

    def as_dict(self) -> dict:
        d = {"elo": _num(self.elo), "lo": _num(self.lo), "hi": _num(self.hi), "err": _num(self.err),
             "pairs": self.pairs, "method": self.method}
        if self.ptnml is not None:
            d["ptnml"] = list(self.ptnml)
        if self.score is not None:
            d["score"] = round(self.score, 6)
        return d


def _num(x):
    if x is None:
        return None
    if isinstance(x, float) and not math.isfinite(x):
        return None if math.isnan(x) else ("inf" if x > 0 else "-inf")
    return round(x, 3) if isinstance(x, float) else x


def pentanomial(ptnml, z: float = Z95) -> EloEstimate:
    """Elo and interval from pentanomial counts (candidate's side: index i = pair score i/4).

    Matches the chess lab's `e1/site.combine`: mean pair score, variance over pairs,
    se = sqrt(var / n), interval endpoints converted to Elo. With zero observed variance
    the interval is undefined (reported as infinite), never zero-width."""
    p = [int(c) for c in ptnml]
    if len(p) != 5 or min(p) < 0:
        raise ValueError(f"pentanomial counts need 5 non-negative entries, got {ptnml}")
    n = sum(p)
    if n == 0:
        raise ValueError("no pairs")
    mu = sum(c * x for c, x in zip(p, XS)) / n
    var = sum(c * (x - mu) ** 2 for c, x in zip(p, XS)) / n
    elo = elo_from_score(mu)
    if var == 0.0 or not 0.0 < mu < 1.0:
        return EloEstimate(elo, -math.inf, math.inf, n, tuple(p), mu)
    se = math.sqrt(var / n)
    lo = elo_from_score(max(mu - z * se, 1e-12))
    hi = elo_from_score(min(mu + z * se, 1 - 1e-12))
    # report the symmetric half-width the lab uses, centred on the estimate
    half = (hi - lo) / 2.0
    return EloEstimate(elo, elo - half, elo + half, n, tuple(p), mu)


def flip(ptnml) -> list[int]:
    """Counts from the other side's point of view."""
    return list(reversed(list(ptnml)))


def pool(ptnmls) -> list[int]:
    out = [0] * 5
    for p in ptnmls:
        for i, c in enumerate(p):
            out[i] += int(c)
    return out


def from_summary(elo: float, err: float, pairs: int | None = None) -> EloEstimate:
    """An estimate known only by its point value and 95% half-width (e.g. copied from a report)."""
    return EloEstimate(elo, elo - err, elo + err, pairs, None, None, "summary")


# --- comparisons -------------------------------------------------------------------

@dataclass(frozen=True)
class Diff:
    """Elo(b) - Elo(a), both measured against the same reference."""

    diff: float
    se: float
    paired: bool
    n: int | None = None
    note: str = ""

    @property
    def err(self) -> float:
        return Z95 * self.se

    @property
    def z(self) -> float:
        return self.diff / self.se if self.se > 0 else math.copysign(math.inf, self.diff)

    @property
    def p(self) -> float:
        return p_two_sided(self.z)

    def as_dict(self):
        return {"diff": _num(self.diff), "err": _num(self.err), "z": _num(self.z), "p": _num(self.p),
                "paired": self.paired, "n": self.n, "note": self.note}


def unpaired_diff(a: EloEstimate, b: EloEstimate) -> Diff:
    """Treats the two estimates as independent. When both met the same openings their
    results are positively correlated, so this overstates the error: conservative."""
    return Diff(b.elo - a.elo, math.hypot(a.se, b.se), False, None,
                "unpaired (independent errors combined); conservative if the openings were shared")


def paired_diff(a_pairs: dict, b_pairs: dict) -> Diff:
    """Opening-by-opening comparison. `a_pairs`/`b_pairs` map a block key (seed, opening)
    to the candidate's pair score in [0, 1]. Only keys on both sides count; a mismatch is
    reported in the note. The score difference is converted to Elo at a's observed level."""
    keys = sorted(set(a_pairs) & set(b_pairs), key=repr)
    n = len(keys)
    if n < 2:
        raise ValueError("fewer than 2 matched pairs")
    d = [b_pairs[k] - a_pairs[k] for k in keys]
    md = sum(d) / n
    sd = math.sqrt(sum((x - md) ** 2 for x in d) / (n - 1))
    mu_a = sum(a_pairs[k] for k in keys) / n
    se_score = sd / math.sqrt(n)
    # delta method: dElo/dscore at mu_a
    mu_a = min(max(mu_a, 1e-6), 1 - 1e-6)
    slope = 400.0 / math.log(10) / (mu_a * (1 - mu_a))
    diff = elo_from_score(min(max(mu_a + md, 1e-9), 1 - 1e-9)) - elo_from_score(mu_a)
    unmatched = len(set(a_pairs) ^ set(b_pairs))
    note = "paired by opening" + (f"; {unmatched} unmatched blocks dropped" if unmatched else "")
    return Diff(diff, se_score * slope, True, n, note)


# --- seed consistency ----------------------------------------------------------------

@dataclass(frozen=True)
class Consistency:
    seeds: list
    elos: list
    same_sign: bool | None
    q: float | None
    df: int
    p: float | None
    i2: float | None

    def as_dict(self):
        return {"seeds": self.seeds, "elos": [_num(e) for e in self.elos], "same_sign": self.same_sign,
                "cochran_q": _num(self.q), "df": self.df, "p": _num(self.p), "i2": _num(self.i2)}


def chi2_sf(x: float, k: int) -> float:
    """Upper tail of chi-square with k degrees of freedom (series for the regularised gamma)."""
    if x <= 0:
        return 1.0
    a, t = k / 2.0, x / 2.0
    # lower regularised gamma by series, upper = 1 - lower; fine for the small k used here
    term = s = 1.0 / a
    n = 1
    while n < 500:
        term *= t / (a + n)
        s += term
        if term < s * 1e-15:
            break
        n += 1
    lower = s * math.exp(-t + a * math.log(t) - math.lgamma(a))
    return max(0.0, min(1.0, 1.0 - lower))


def seed_consistency(per_seed: dict, reference_value: float = 0.0) -> Consistency:
    """Do independent seeds tell the same story? `per_seed` maps seed -> EloEstimate.
    Reports whether every seed falls on the same side of `reference_value` and Cochran's Q
    (heterogeneity beyond sampling error; small p = seeds disagree more than chance)."""
    seeds = sorted(per_seed)
    ests = [per_seed[s] for s in seeds]
    elos = [e.elo for e in ests]
    signs = {math.copysign(1, e - reference_value) for e in elos if e != reference_value}
    same = (len(signs) == 1) if elos else None
    ok = [e for e in ests if math.isfinite(e.se) and e.se > 0]
    if len(ok) < 2 or len(ok) != len(ests):
        return Consistency(seeds, elos, same, None, max(len(ests) - 1, 0), None, None)
    w = [1 / e.se ** 2 for e in ok]
    m = sum(wi * e.elo for wi, e in zip(w, ok)) / sum(w)
    q = sum(wi * (e.elo - m) ** 2 for wi, e in zip(w, ok))
    df = len(ok) - 1
    i2 = max(0.0, (q - df) / q) if q > 0 else 0.0
    return Consistency(seeds, elos, same, q, df, chi2_sf(q, df), i2)


# --- multiple comparisons -------------------------------------------------------------

def holm(pvals: dict, alpha: float = 0.05) -> dict:
    """Holm-Bonferroni step-down. Returns {key: {"p": p, "p_adj": adjusted p, "reject": bool}}."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out, running, stop = {}, 0.0, False
    for i, (k, p) in enumerate(items):
        adj = min(1.0, max(running, (m - i) * p))
        running = adj
        rej = (not stop) and p <= alpha / (m - i)
        if not rej:
            stop = True
        out[k] = {"p": p, "p_adj": adj, "reject": rej}
    return out


def benjamini_hochberg(pvals: dict, q: float = 0.05) -> dict:
    """False-discovery-rate control (reported beside Holm, never instead of it)."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    adj = [0.0] * m
    prev = 1.0
    for i in range(m - 1, -1, -1):
        prev = min(prev, items[i][1] * m / (i + 1))
        adj[i] = prev
    return {k: {"p": p, "p_adj": a, "reject": a <= q} for (k, p), a in zip(items, adj)}


# --- equivalence and non-inferiority ------------------------------------------------

@dataclass(frozen=True)
class Equivalence:
    margin: float
    lo90: float
    hi90: float
    equivalent: bool
    p_tost: float
    non_inferior: bool

    def as_dict(self):
        return {k: _num(v) for k, v in self.__dict__.items()}


def tost(elo: float, se: float, margin: float) -> Equivalence:
    """Two one-sided tests at 5% each: equivalent to the reference within +/-margin Elo
    iff the 90% interval lies inside (-margin, +margin). Non-inferior iff the one-sided
    95% lower bound (= the 90% interval's lower end) is above -margin."""
    if margin <= 0:
        raise ValueError("margin must be positive")
    lo, hi = elo - Z90 * se, elo + Z90 * se
    if se > 0:
        p_lower = norm_sf((elo + margin) / se)   # H0: elo <= -margin
        p_upper = norm_sf((margin - elo) / se)   # H0: elo >= +margin
        p = max(p_lower, p_upper)
    else:
        p = 0.0 if -margin < elo < margin else 1.0
    return Equivalence(margin, lo, hi, -margin < lo and hi < margin, p, lo > -margin)


# --- planning -----------------------------------------------------------------------

def pairs_needed(half_width_elo: float, pair_sd: float = 0.27, z: float = Z95, at_elo: float = 0.0) -> int:
    """Pairs for a 95% interval of +/- `half_width_elo` around `at_elo`. `pair_sd` is the
    standard deviation of one pair score (0.27 = E1 matches near the original: K2 0.26, U1 0.28; measure yours)."""
    mu = score_from_elo(at_elo)
    slope = 400.0 / math.log(10) / (mu * (1 - mu))
    return math.ceil((z * pair_sd * slope / half_width_elo) ** 2)


def pair_sd(ptnml) -> float:
    p = list(ptnml)
    n = sum(p)
    mu = sum(c * x for c, x in zip(p, XS)) / n
    return math.sqrt(sum(c * (x - mu) ** 2 for c, x in zip(p, XS)) / n)
