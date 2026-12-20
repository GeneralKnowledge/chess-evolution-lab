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
                                  "units_differ": r.get("units_differ", False), "white": [0, 0, 0], "black": [0, 0, 0],
                                  "b_nodes": []})
        g["runs"].append(r["run"])
        g["b_nodes"] += _nodes_of(r["run"], r["b"])
        for p in load_pairs(r["run"]):
            if "pair_score" not in p:
                continue
            g["scores"].append(p["pair_score"])
            for x in p["games"]:
                i = {1.0: 0, 0.5: 1, 0.0: 2}[x["score"]]
                g["wdl"][i] += 1
                g["white" if x["cand_white"] else "black"][i] += 1
    out = {}
    for k, g in groups.items():
        e = stats.pentanomial(g["scores"], tuple(g["wdl"])).as_dict() if g["scores"] else None
        bn = sorted(g.get("b_nodes", []))
        out[k] = {"elo": e, "runs": g["runs"], "skipped": g["skipped"] if not g["scores"] else None,
                  "units_differ": g["units_differ"], "white": g.get("white"), "black": g.get("black"),
                  "b_median_nodes": bn[len(bn) // 2] if bn else None}
    return out


def _nodes_of(run: str, eid: str) -> list[int]:
    """Nodes per move the engine `eid` reported in this run's PGN (n=... comments)."""
    import re
    p = os.path.join(run, "games.pgn")
    if not os.path.exists(p):
        return []
    from challenger import pgn as pgnmod
    out = []
    for g in pgnmod.read(p):
        white_is_b = g.white.split("@")[0] == eid
        start_white = g.fen is None or g.fen.split()[1] == "w"
        for i, (_, c) in enumerate(g.moves):
            mover_white = (i % 2 == 0) == start_white
            if mover_white == white_is_b and (m := re.search(r"n=(\d+)", c)):
                out.append(int(m.group(1)))
    return out


POLICY_ONLY = 4         # an NN engine at <= 4 visits per move is effectively its policy net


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
    lines = ["| a | b | condition | level | score (a) | Elo for a [95%] | a as white / as black (W-D-L) | b nodes/move (median) | note |",
             "|---|---|---|---|---|---|---|---|---|"]
    for a, b in pairs:
        ks = sorted((k for k in P if k[:2] == (a, b)), key=lambda k: (k[2], k[3]))
        for k in ks:
            v = P[k]
            note = []
            if v["skipped"]:
                note.append(f"not run: {v['skipped']}")
            if v["units_differ"]:
                note.append("node units differ")
            bn = v.get("b_median_nodes")
            if bn is not None and bn <= POLICY_ONLY and k[2] != "native" and P[k].get("units_differ") is not None \
                    and _is_nn(b, rows):
                note.append("b effectively policy-only")
            e = v["elo"]
            score = f"{e['wins'] + e['draws'] / 2:g}/{e['games']}" if e else "-"
            wb = (f"{'-'.join(map(str, v['white']))} / {'-'.join(map(str, v['black']))}" if v.get("white") else "-")
            lines.append(f"| {a} | {b} | {k[2]} | {k[3]} | {score} | {_short(e) if e else '-'} | {wb} | "
                         f"{bn if bn is not None else '-'} | {'; '.join(note)} |")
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


def _is_nn(eid: str, rows: list[dict]) -> bool:
    for r in rows:
        if r["b"] == eid:
            return (r.get("b_info") or {}).get("unit_class") == "nn-playout"
    return False


def games_csv(rows: list[dict]) -> str:
    """Game-level results: one line per game, for checking any Elo by hand."""
    out = ["condition,level,a,b,set,seed,round,a_white,result_for_a,termination,plies,run"]
    for r in rows:
        if r.get("skipped") or not os.path.exists(os.path.join(r["run"], "pairs.jsonl")):
            continue
        for p in load_pairs(r["run"]):
            for g in p["games"]:
                out.append(f"{r['condition']},{r['tag']},{r['a']},{r['b']},{r['oset']},{r['seed']},{p['round']},"
                           f"{int(g['cand_white'])},{g['score']},{g['termination']},{g['plies']},"
                           f"{r['run'].split('/runs/', 1)[-1]}")
    return "\n".join(out) + "\n"


def _short(e):
    f = lambda x: x if isinstance(x, str) else f"{x:+.0f}"
    return f"{f(e['elo'])} [{f(e['elo_lo'])}, {f(e['elo_hi'])}]"
