"""League standings: per pairing and condition, pooled over opening sets and seeds.

The headline view puts equal_nodes and equal_time side by side for each pairing. When
they disagree, the gap says how much of a result comes from speed (positions per second)
rather than from what the engine does with each position.
"""

from __future__ import annotations

import math
import os

from challenger import stats
from challenger.match import load_pairs

from .schedule import elo_text


def _num(x):
    if isinstance(x, (int, float)):
        return float(x)
    return math.inf if x == "inf" else -math.inf


def pool(rows: list[dict]) -> dict:
    """(a, b, condition, tag) -> pooled pentanomial Elo for a (the first engine)."""
    groups: dict[tuple, dict] = {}
    for r in rows:
        if r.get("skipped"):
            k = (r["a"], r["b"], r["condition"], r["tag"])
            groups.setdefault(k, {"scores": [], "wdl": [0, 0, 0], "runs": [], "skipped": r["skipped"],
                                  "units_differ": r.get("units_differ", False)})
            continue
        if not os.path.exists(os.path.join(r["run"], "pairs.jsonl")):
            continue
        k = (r["a"], r["b"], r["condition"], r["tag"])
        g = groups.setdefault(k, {"scores": [], "wdl": [0, 0, 0], "runs": [], "skipped": None,
                                  "units_differ": r.get("units_differ", False)})
        g["runs"].append(r["run"])
        for p in load_pairs(r["run"]):
            if "pair_score" not in p:
                continue
            g["scores"].append(p["pair_score"])
            for x in p["games"]:
                g["wdl"][{1.0: 0, 0.5: 1, 0.0: 2}[x["score"]]] += 1
    out = {}
    for k, g in groups.items():
        e = stats.pentanomial(g["scores"], tuple(g["wdl"])).as_dict() if g["scores"] else None
        out[k] = {"elo": e, "runs": g["runs"], "skipped": g["skipped"] if not g["scores"] else None,
                  "units_differ": g["units_differ"]}
    return out


def speed_gap(nodes: dict | None, timed: dict | None) -> dict | None:
    """equal_time Elo minus equal_nodes Elo with an approximate 95% interval (independent
    samples, normal approximation on the Elo scale). Positive: engine a gains when the
    clock, not the node count, is equal (it is faster per position than b)."""
    if not nodes or not timed:
        return None
    vals = [_num(nodes[k]) for k in ("elo", "elo_lo", "elo_hi")] + [_num(timed[k]) for k in ("elo", "elo_lo", "elo_hi")]
    if not all(math.isfinite(v) for v in vals):
        return {"gap": None, "note": "one side scored 0% or 100%: no finite gap"}
    se = math.hypot((vals[2] - vals[1]) / 3.92, (vals[5] - vals[4]) / 3.92)
    d = vals[3] - vals[0]
    return {"gap": d, "lo": d - 1.96 * se, "hi": d + 1.96 * se}


def table(rows: list[dict]) -> str:
    P = pool(rows)
    pairs = sorted({(a, b) for a, b, _, _ in P})
    lines = ["| a | b | condition | level | result for a | note |", "|---|---|---|---|---|---|"]
    for a, b in pairs:
        ks = sorted((k for k in P if k[:2] == (a, b)), key=lambda k: (k[2], k[3]))
        for k in ks:
            v = P[k]
            note = []
            if v["skipped"]:
                note.append(f"not run: {v['skipped']}")
            if v["units_differ"]:
                note.append("node units differ")
            lines.append(f"| {a} | {b} | {k[2]} | {k[3]} | {elo_text(v['elo']) if v['elo'] else '-'} | "
                         f"{'; '.join(note)} |")
    lines += ["", "Speed gap (equal_time minus equal_nodes, lowest level of each, for a):", "",
              "| a | b | equal_nodes | equal_time | gap [95%] |", "|---|---|---|---|---|"]
    for a, b in pairs:
        n = sorted((k for k in P if k[:3] == (a, b, "equal_nodes") and P[k]["elo"]), key=lambda k: int(k[3][1:]))
        t = sorted((k for k in P if k[:3] == (a, b, "equal_time") and P[k]["elo"]),
                   key=lambda k: float(k[3][2:].split("+")[0]))
        if not n or not t:
            continue
        g = speed_gap(P[n[0]]["elo"], P[t[0]]["elo"])
        gt = "-" if not g or g.get("gap") is None else f"{g['gap']:+.0f} [{g['lo']:+.0f}, {g['hi']:+.0f}]"
        lines.append(f"| {a} | {b} | {n[0][3]} {_short(P[n[0]]['elo'])} | {t[0][3]} {_short(P[t[0]]['elo'])} | {gt} |")
    return "\n".join(lines)


def _short(e):
    f = lambda x: x if isinstance(x, str) else f"{x:+.0f}"
    return f"{f(e['elo'])} [{f(e['elo_lo'])}, {f(e['elo_hi'])}]"
