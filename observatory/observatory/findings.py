"""Formal findings: conclusions a person has accepted, each tied to the evidence that backs it.

A finding is written by hand in registry/findings/*.json (who decided it, when, and the
statement in their words). Where a finding carries a "check", the observatory recomputes
the numbers from the registry on every report, so a finding whose evidence changes (a new
import, a corrected count) is flagged instead of silently going stale.

Check types:
  rank_stability   models grouped by a card field; rank by Elo at a screening stage and at
                   a confirmation stage within each group; counts rank changes and leaders kept.
  estimates        each listed model's pooled Elo at a stage, with the 95% interval.
  noninferiority   descriptive: which listed models have a lower 95% bound above a margin.
"""
from __future__ import annotations

from .analysis import strength
from .records import Registry

KINDS = ("methodological", "negative", "positive", "descriptive")


def _field(model, path):
    v = model
    for part in path.split("."):
        v = getattr(v, part, None) if not isinstance(v, dict) else v.get(part)
        if v is None:
            return None
    return v


def _est(reg, mid, ref, stage):
    s = strength(reg.active_observations(), mid, ref, stage)
    return s.pooled if s else None


def _rank_stability(reg, chk):
    ref, groups = chk["reference"], {}
    for mid in chk["models"]:
        groups.setdefault(_field(reg.model(mid), chk["group_by"]), []).append(mid)
    out, changed, kept, total, missing = [], 0, 0, 0, []
    for g in sorted(groups, key=lambda x: (x is None, x)):
        rows = []
        for mid in groups[g]:
            a, b = _est(reg, mid, ref, chk.get("screening_stage", "screening")), _est(reg, mid, ref, chk.get("confirmation_stage", "confirmation"))
            if a is None or b is None:
                missing.append(mid)
                continue
            rows.append((mid, a.elo, b.elo))
        r1 = {m: i + 1 for i, (m, *_r) in enumerate(sorted(rows, key=lambda r: -r[1]))}
        r2 = {m: i + 1 for i, (m, *_r) in enumerate(sorted(rows, key=lambda r: -r[2]))}
        for m, a, b in rows:
            out.append({"group": g, "model": m, "label": reg.model(m).label, "screening_elo": round(a, 1),
                        "confirmation_elo": round(b, 1), "screening_rank": r1[m], "confirmation_rank": r2[m]})
        changed += sum(r1[m] != r2[m] for m in r1)
        kept += any(r1[m] == 1 and r2[m] == 1 for m in r1)
        total += len(rows)
    got = {"rank_changed": changed, "models": total, "groups": len(groups), "leader_kept": kept}
    return got, out, missing


def _estimates(reg, chk):
    rows, missing = [], []
    for mid in chk["models"]:
        e = _est(reg, mid, chk["reference"], chk.get("stage", "confirmation"))
        if e is None:
            missing.append(mid)
            continue
        rows.append({"model": mid, "label": reg.model(mid).label, "elo": round(e.elo, 1),
                     "err": round(e.err, 1), "lo": round(e.lo, 1), "hi": round(e.hi, 1), "pairs": e.pairs})
    return {"models": len(rows)}, rows, missing


def _noninferiority(reg, chk):
    got, rows, missing = _estimates(reg, chk)
    m = chk["margin"]
    for r in rows:
        r["passes"] = r["lo"] > m
    got["pass"] = sum(r["passes"] for r in rows)
    got["closest"] = max(rows, key=lambda r: r["lo"])["model"] if rows else None
    return got, rows, missing


CHECKS = {"rank_stability": _rank_stability, "estimates": _estimates, "noninferiority": _noninferiority}


def evaluate(reg: Registry, f: dict) -> dict:
    """Recompute a finding's check. status: ok (matches what was recorded), changed (the
    evidence now says something else), incomplete (some evidence is not in the registry),
    or unchecked (the finding has no check)."""
    res = {k: v for k, v in f.items() if not k.startswith("_")}
    chk = f.get("check")
    if not chk:
        res["status"] = "unchecked"
        return res
    got, rows, missing = CHECKS[chk["type"]](reg, chk)
    exp = chk.get("expect", {})
    diff = {k: {"recorded": v, "now": got.get(k)} for k, v in exp.items() if got.get(k) != v}
    res.update(computed=got, rows=rows, missing=missing, mismatch=diff,
               status="incomplete" if missing else ("changed" if diff else "ok"))
    return res


def validate(reg: Registry) -> list[str]:
    errs = []
    for fid, f in reg.findings.items():
        if f.get("kind") not in KINDS:
            errs.append(f"finding {fid}: kind {f.get('kind')!r} not in {KINDS}")
        for k in ("statement", "decided_by", "decided_at"):
            if not f.get(k):
                errs.append(f"finding {fid}: missing {k}")
        chk = f.get("check")
        if chk:
            if chk.get("type") not in CHECKS:
                errs.append(f"finding {fid}: unknown check {chk.get('type')!r}")
            for mid in chk.get("models", []) + [chk.get("reference")]:
                if mid and mid not in reg.models:
                    errs.append(f"finding {fid}: unknown model {mid}")
    return errs
