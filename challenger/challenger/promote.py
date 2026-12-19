"""Promotion: a challenger replaces the champion only if it
  1. beats the champion head to head (95% lower bound > 0, paired openings), and
  2. passes the protected Stockfish benchmark: on the same blocks (opponent, opening
     set, opening, colours, seed) it is not worse than the champion overall, and not
     significantly worse against any protected opponent.

Statistics and rules come from evolution_core (blocks matched by id, named strata,
rules that fail closed); the estimator is ours (pentanomial pair scores, Elo units).
"""

from __future__ import annotations

import math

from evolution_core.evaluation import Block, Estimate, evidence, pair
from evolution_core.promotion import All, LowerBoundAbove, NoConditionWorse, NonInferior

from . import stats
from .match import load_pairs


class PairedElo:
    """Estimator over matched blocks whose values are pair scores (0..2)."""

    name = "paired-elo"

    def __call__(self, pairs):
        a = [p.a.value for p in pairs]
        b = [p.b.value for p in pairs]
        if len(pairs) < 2:
            return Estimate(0.0, None, None, len(pairs), self.name)
        d = stats.paired_diff(a, b)
        return Estimate(d.elo_diff, d.elo_lo, d.elo_hi, d.n, self.name, extra={"score_diff": d.diff})


def blocks(run_dirs: list[str]) -> list[Block]:
    out = []
    for d in run_dirs:
        for p in load_pairs(d):
            if "pair_score" not in p:
                continue
            bid = (p["opponent"], p["oset"], p["role"], p["seed"], p["opening"])
            out.append(Block(bid, p["pair_score"], stratum=p["opponent"]))
    return out


def head_to_head(run_dirs: list[str]) -> Estimate:
    """Challenger (the match's candidate) vs champion (its opponent)."""
    scores = []
    for d in run_dirs:
        scores += [p["pair_score"] for p in load_pairs(d) if "pair_score" in p]
    r = stats.pentanomial(scores)
    fin = lambda x: x if math.isfinite(x) else (1e9 if x > 0 else -1e9)
    return Estimate(fin(r.elo), fin(r.elo_lo), fin(r.elo_hi), r.pairs, "pentanomial", extra={"score": r.score})


def decide(h2h_dirs: list[str], champion_bench: list[str], challenger_bench: list[str],
           protected: list[str], margin_elo: float = -10.0) -> dict:
    from .competitions import standin_status
    if standin_status(list(h2h_dirs) + list(challenger_bench)):
        return {"promote": False, "reason": "the challenger is a stand-in; stand-ins are never promoted",
                "evidence": {}}
    a, b = blocks(champion_bench), blocks(challenger_bench)
    # Only protected opponents count; any other opponent in the runs is ignored visibly.
    a = [x for x in a if x.stratum in protected]
    b = [x for x in b if x.stratum in protected]
    ev = evidence(pair(a, b), PairedElo())
    ev["h2h"] = head_to_head(h2h_dirs)
    rule = All(LowerBoundAbove(0.0, key="h2h"),
               NonInferior(margin_elo, key="overall"),
               NoConditionWorse({o: margin_elo for o in protected}))
    d = rule.decide(ev)
    return {"promote": d.ok, "reason": d.reason,
            "evidence": {k: {"mean": e.mean, "lo": e.lo, "hi": e.hi, "n": e.n, "method": e.method}
                         for k, e in ev.items()}}
