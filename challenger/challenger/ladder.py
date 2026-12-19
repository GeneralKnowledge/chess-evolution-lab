"""The opponent ladder: calibrate the gaps between rungs, then place a candidate on it.

Calibration plays each rung against the next one up (paired openings, search role)
and chains the gaps into a scale anchored at the lowest rung (0 Elo). Placement plays
the candidate against rungs and combines `rung Elo + measured Elo` with inverse-
variance weights, using only matches whose score is informative (not near 0 or 1).
The result is the candidate's strength on the Stockfish-ladder scale, with a 95% CI.
"""

from __future__ import annotations

import json
import math
import os

from . import config as cfgmod
from . import stats
from .match import load_pairs

INFORMATIVE = (0.05, 0.95)


def ladder_ids(cfg: dict) -> list[str]:
    return [r["id"] for r in cfg["ladder"]["rungs"]]


def _elo_se(scores) -> tuple[float, float] | None:
    r = stats.pentanomial(scores)
    if not (INFORMATIVE[0] <= r.score <= INFORMATIVE[1]):
        return None
    se = (r.elo_hi - r.elo_lo) / (2 * stats.Z95)
    return r.elo, se


def chain(gaps: list[dict]) -> dict:
    """gaps: [{"lower": id, "upper": id, "scores": [...] (upper's view)}] in ladder order."""
    scale = {}
    if not gaps:
        return scale
    scale[gaps[0]["lower"]] = {"elo": 0.0, "se": 0.0}
    for g in gaps:
        lo = scale.get(g["lower"])
        es = _elo_se(g["scores"])
        if lo is None or es is None:
            scale[g["upper"]] = {"elo": None, "se": None, "why": "gap not measurable (score outside 5-95%)"}
            continue
        e, se = es
        scale[g["upper"]] = {"elo": lo["elo"] + e, "se": math.hypot(lo["se"], se), "gap": e, "gap_se": se}
    return scale


def place(scale: dict, results: dict[str, list[float]]) -> dict:
    """results: rung id -> candidate pair scores vs that rung."""
    num = den = 0.0
    used = []
    for rid, scores in results.items():
        s = scale.get(rid)
        es = _elo_se(scores)
        if not s or s.get("elo") is None or es is None:
            continue
        e, se = es
        tot = math.hypot(se, s["se"])
        w = 1 / tot ** 2 if tot > 0 else 1e9
        num += w * (s["elo"] + e)
        den += w
        used.append({"rung": rid, "estimate": s["elo"] + e, "se": tot})
    if not den:
        return {"elo": None, "why": "no informative rung (candidate wins or loses almost everything)", "used": used}
    m, se = num / den, math.sqrt(1 / den)
    return {"elo": m, "lo": m - stats.Z95 * se, "hi": m + stats.Z95 * se, "used": used,
            "note": "Elo on the Stockfish-ladder scale (lowest rung = 0); rung errors are treated as independent"}


def scores_from_dirs(dirs: list[str]) -> list[float]:
    out = []
    for d in dirs:
        out += [p["pair_score"] for p in load_pairs(d) if "pair_score" in p]
    return out


def save_scale(scale: dict, home: str) -> str:
    p = os.path.join(home, "ladder_scale.json")
    json.dump(scale, open(p, "w"), indent=1)
    return p


def load_scale(home: str) -> dict:
    return json.load(open(os.path.join(home, "ladder_scale.json")))


def rung_engine(cfg, sf, rid, verify=True):
    return cfgmod.opponent(cfg, sf, rid, verify=verify)
