"""Importers: read a lab's finished outputs (or copies of them) and turn them into
observatory records. They never write to the source. A SQLite source is opened
read-only and snapshotted into memory first, so an active lab is not locked.

Every importer checks the orientation of the pentanomial counts against the Elo the
lab itself reported for the same record and refuses the record if neither
orientation reproduces it, so a convention change upstream cannot silently flip a
result.
"""

from __future__ import annotations

import json
import math
import os
import sqlite3

from . import stats

E1_REFERENCE = "sf18-small/K0"
E1_CONDITIONS = {"nodes": 20000, "book": "UHO_Lichess_4852_v1", "engine": "sf_18+sf18-chesslab.patch"}


class ImportRefused(ValueError):
    pass


def candidate_side(ptnml, reported_elo, tol: float = 0.6) -> list[int]:
    """Return counts from the candidate's side, using the lab's reported Elo to decide
    the orientation (the chess lab stores counts from the reference's side)."""
    p = [int(x) for x in ptnml]
    if reported_elo is None or (isinstance(reported_elo, float) and math.isnan(reported_elo)):
        raise ImportRefused(f"no reported Elo to check the orientation of {p}")
    as_is = stats.pentanomial(p).elo
    flipped = stats.pentanomial(stats.flip(p)).elo
    def close(x):
        if math.isinf(reported_elo) or math.isinf(x):
            return math.isinf(reported_elo) and math.isinf(x) and (reported_elo > 0) == (x > 0)
        return abs(x - reported_elo) <= tol
    if close(flipped) and not close(as_is):
        return stats.flip(p)
    if close(as_is) and not close(flipped):
        return p
    if close(as_is) and close(flipped):     # symmetric counts: orientation does not matter
        return p
    raise ImportRefused(f"counts {p} give {as_is:+.1f} or {flipped:+.1f}, lab reported {reported_elo:+.1f}")


# --- chess lab: E1 results page (site/results.json) ---------------------------------

def chesslab_site(path: str, commit: str | None = None) -> tuple[list[dict], list[dict]]:
    """Screening matches from the E1 results page: every variant vs its own original net,
    seed 1 (U1's re-check pooled 4 matches), 20k nodes/move."""
    with open(path) as f:
        rows = json.load(f)
    models, obs = [], []
    for r in rows:
        net = r["net"]
        mid = f"sf18-{net}/{r['variant']}"
        spec = r.get("spec") or {}
        trained = spec.get("trained")
        models.append({
            "id": mid, "label": f"{net} {r['variant']}", "domain": "chess", "family": f"sf18-{net}-nnue",
            "size_bytes": r.get("packed_xz_bytes"), "size_kind": "packed container + xz (E1 size metric)",
            "size_exact": True, "arch": _ARCH[net], "params": _PARAMS[net],
            "is_reference": r["variant"] == "K0",
            "compression": {} if r["variant"] == "K0" else {
                "method": "QAT distillation" if trained else "post-training quantisation",
                "allocation": _allocation(spec), "spec": spec},
            "training": ({"kind": "qat-distill", "teacher": E1_REFERENCE, "epochs": trained.get("epochs"),
                          "history": ["original SF18 small net", f"QAT {trained.get('scheme')} g{trained.get('group')}"]}
                         if trained else {"kind": "none" if r["variant"] == "K0" else "ptq",
                                          "history": ["original Stockfish 18 net"]}),
            "provenance": f"chesslab site/results.json{' @' + commit if commit else ''} ({r.get('time')})",
            "speed": {k: v for k, v in (r.get("bench") or {}).items() if k in ("nps", "peak_rss_mb")},
        })
        m = r.get("match")
        if not m:
            continue
        rep = m.get("elo_b_vs_a")
        ptn = candidate_side(m["ptnml"], rep)
        obs.append({
            "id": f"e1site/{net}/{r['variant']}/s{m.get('seed')}", "model": mid,
            "reference": f"sf18-{net}/K0", "stage": "screening", "seed": m.get("seed"),
            "ptnml": ptn, "conditions": {**E1_CONDITIONS, "nodes": m.get("nodes", 20000)},
            "source": {"importer": "chesslab-site", "path": "experiments/chesslab/site/results.json",
                       "commit": commit, "matches": m.get("matches", 1), "games": m.get("games"),
                       **({"note": f"{m['matches']} matches pooled; results.json records only the first seed"}
                          if m.get("matches", 1) > 1 else {})},
            "time": r.get("time"),
        })
    return models, obs


_ARCH = {"small": "HalfKAv2_hm 22,528 -> 128 x2, 8 layer stacks (SF18 small net)",
         "big": "FullThreats 79,856 + HalfKAv2_hm 22,528 -> 1,024 x2, 8 layer stacks (SF18 big net)"}
# Feature-transformer weights + PSQT only (the dense layers after it are tiny by comparison).
_PARAMS = {"small": 22528 * 128 + 22528 * 8, "big": (79856 + 22528) * 1024 + (79856 + 22528) * 8}


def _allocation(spec: dict) -> str:
    if "trained" in spec:
        t = spec["trained"]
        return t.get("tiers") or f"all {t.get('scheme')}"
    ft = spec.get("ft.psq")
    if not ft:
        return ""
    if ft[0] == "tiered":
        return "usage-tiered " + ", ".join(f"{int(round(f * 100))}% {s}" for f, s in ft[1])
    return f"uniform {ft[0]}" + (f" g{ft[2]}" if ft[2] else "")


# --- chess lab: PCL lab database (E1 funnel and confirmation) -----------------------

def _open_ro_snapshot(db_path: str) -> sqlite3.Connection:
    src = sqlite3.connect(f"file:{os.path.abspath(db_path)}?mode=ro", uri=True)
    mem = sqlite3.connect(":memory:")
    src.backup(mem)
    src.close()
    return mem


def chesslab_labdb(lab_dir: str, freeze_path: str | None = None, commit: str | None = None,
                   stages=("prelim", "confirm", "final")) -> tuple[list[dict], list[dict]]:
    """Match jobs from a PCL lab (lab.db). Stage mapping: prelim -> screening,
    confirm -> confirmation, final -> final. Candidate cards come from the candidates table
    and, when given, the frozen confirmation manifest (net hashes)."""
    db = _open_ro_snapshot(os.path.join(lab_dir, "lab.db"))
    frozen = {}
    if freeze_path:
        with open(freeze_path) as f:
            frozen = {c["id"]: c for c in json.load(f).get("candidates", [])}
    cards = {}
    for cid, pop, genome, nbytes, budget in db.execute(
            "select id, population, genome, bytes, budget from candidates"):
        cards[cid] = {
            "id": f"e1/cand-{cid}", "label": f"{pop} #{cid} @{budget / 1e6:.2f} MB", "domain": "chess",
            "family": "sf18-small-nnue", "size_bytes": nbytes, "size_kind": "packed container + xz (E1 size metric)",
            "size_exact": True, "arch": _ARCH["small"], "params": _PARAMS["small"],
            "compression": {"method": "evolved mixed precision", "allocation": pop, "budget_bytes": budget,
                            "genome": json.loads(genome) if genome else None},
            "training": {"kind": "ptq", "history": ["original SF18 small net", f"evolutionary allocation ({pop})"]},
            "sha256": frozen.get(cid, {}).get("net_sha256"),
            "provenance": f"chesslab PCL lab.db candidate {cid}{' @' + commit if commit else ''}",
        }
    smap = {"prelim": "screening", "confirm": "confirmation", "final": "final"}
    obs, used = [], set()
    for jid, cid, stage, seed, metrics, finished in db.execute(
            "select id, cand, stage, seed, metrics, finished from jobs where status='done' and kind='match'"):
        if stage not in stages or not metrics:
            continue
        m = json.loads(metrics)
        if "ptnml" not in m:
            continue
        ptn = candidate_side(m["ptnml"], m.get("elo"))
        used.add(cid)
        obs.append({
            "id": f"e1lab/job-{jid}", "model": f"e1/cand-{cid}", "reference": E1_REFERENCE,
            "stage": smap[stage], "seed": seed if seed is not None else m.get("seed"), "ptnml": ptn,
            "conditions": dict(E1_CONDITIONS),
            "source": {"importer": "chesslab-labdb", "job": jid, "commit": commit, "games": m.get("games")},
            "time": _iso(finished),
        })
    db.close()
    return [cards[c] for c in sorted(used) if c in cards], obs


def _iso(t):
    if t is None:
        return None
    import datetime
    return datetime.datetime.fromtimestamp(float(t), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- chess lab: confirmation report (results/e1-confirm.json) -----------------------

_E1_METHOD = {"evo-activity": "evolved mixed precision", "evo-sensitivity": "evolved mixed precision",
              "hand-sensitivity": "hand layout (sensitivity tiers)", "reference": "fixed reference net"}


def chesslab_confirm_report(path: str, commit: str | None = None) -> tuple[list[dict], list[dict]]:
    """The output of e1/confirm_report.py: per-seed match metrics for every finalist."""
    with open(path) as f:
        rep = json.load(f)
    models, obs = [], []
    for c in rep["candidates"]:
        cid = c["id"]
        models.append({
            "id": f"e1/cand-{cid}", "label": f"{c['population']} #{cid} @{c['budget'] / 1e6:.2f} MB",
            "domain": "chess", "family": "sf18-small-nnue", "size_bytes": c["bytes"],
            "size_kind": "packed container + xz (E1 size metric)", "size_exact": True,
            "arch": _ARCH["small"], "params": _PARAMS["small"],
            "compression": {"method": _E1_METHOD.get(c["population"], c["population"]),
                            "allocation": c["population"], "budget_bytes": c["budget"]},
            "training": {"kind": "ptq", "history": ["original SF18 small net", c["population"]]},
            "sha256": c.get("net_sha256"),
            "provenance": f"chesslab results/e1-confirm.json{' @' + commit if commit else ''}",
        })
        for seed, m in sorted(c.get("seeds", {}).items()):
            if "ptnml" not in m:
                continue
            obs.append({"id": f"e1conf/cand-{cid}/s{seed}", "model": f"e1/cand-{cid}", "reference": E1_REFERENCE,
                        "stage": "confirmation", "seed": int(seed), "ptnml": candidate_side(m["ptnml"], m.get("elo")),
                        "conditions": dict(E1_CONDITIONS),
                        "source": {"importer": "chesslab-confirm-report", "commit": commit, "games": m.get("games")}})
        p = c.get("prelim")
        if p and "ptnml" in p:
            obs.append({"id": f"e1conf/cand-{cid}/prelim", "model": f"e1/cand-{cid}", "reference": E1_REFERENCE,
                        "stage": "screening", "seed": p.get("seed", 11), "ptnml": candidate_side(p["ptnml"], p.get("elo")),
                        "conditions": dict(E1_CONDITIONS),
                        "source": {"importer": "chesslab-confirm-report", "commit": commit}})
    return models, obs


# --- merging into a registry ---------------------------------------------------------

def merge_models(existing: list[dict], new: list[dict]) -> list[dict]:
    """Add imported cards; an existing card keeps every field it already has (hand edits win)."""
    by = {m["id"]: m for m in existing}
    for m in new:
        if m["id"] in by:
            for k, v in m.items():
                if by[m["id"]].get(k) is None:  # fill gaps; hand edits win
                    by[m["id"]][k] = v
        else:
            by[m["id"]] = m
            existing.append(m)
    return existing
