"""Strength-versus-size frontier: a Pareto classification, nothing more.

Being on the frontier says only that no smaller-or-equal model is stronger. It is
never a claim that a model is as strong as the original; that takes a preregistered
non-inferiority or equivalence claim.

Each model gets its best available estimate (final > confirmation > screening) against
one reference under one set of match conditions. Models measured under different
conditions are never placed on the same frontier.

Dominance is decided with the uncertainty, not the point estimates:
  dominated         another model is no larger AND significantly stronger
                    (difference > 1.96 x combined se)
  tied              another model is no larger and stronger on the point estimate,
                    but not significantly
  frontier          (shown as "Pareto-optimal") nothing no larger is stronger, even on
                    the point estimate
"""

from __future__ import annotations

import math

from . import stats
from .analysis import best_strength
from .records import Registry


def points(reg: Registry, reference: str, models: list | None = None, measure: str = "equal nodes") -> list[dict]:
    out = []
    for mid, m in reg.models.items():
        if models is not None and mid not in models:
            continue
        if mid == reference:
            continue
        s = best_strength(reg, mid, reference, measure)
        if not s or m.size_bytes is None:
            continue
        out.append({"model": mid, "label": m.label or mid, "size": m.size_bytes, "size_exact": m.size_exact,
                    "stage": s.stage, "conditions": s.conditions, "est": s.pooled, "seeds": s.seeds,
                    "summary_only": s.summary_only, "family": m.family,
                    "method": m.compression.get("method", "") or m.training.get("kind", "")})
    return out


def classify(pts: list[dict], z: float = stats.Z95) -> list[dict]:
    """Adds 'frontier_status' and 'dominated_by' to each point (in place); returns the list.
    Points are compared only within the same match conditions."""
    for p in pts:
        e = p["est"]
        p["frontier_status"], p["dominated_by"] = "frontier", None
        if not math.isfinite(e.elo):
            p["frontier_status"] = "unmeasurable"
            continue
        for q in pts:
            if q is p or q["conditions"] != p["conditions"] or not math.isfinite(q["est"].elo):
                continue
            if q["size"] > p["size"] or (q["size"] == p["size"] and q["est"].elo <= e.elo):
                continue
            if q["est"].elo <= e.elo:
                continue
            d = stats.unpaired_diff(e, q["est"])
            if math.isfinite(d.se) and d.diff > z * d.se:
                p["frontier_status"], p["dominated_by"] = "dominated", q["model"]
                break
            p["frontier_status"], p["dominated_by"] = "tied", q["model"]
    return pts


def frontier_line(pts: list[dict]) -> list[dict]:
    """Points on the frontier, ordered by size (for drawing the step line)."""
    return sorted([p for p in pts if p["frontier_status"] == "frontier"], key=lambda p: p["size"])
