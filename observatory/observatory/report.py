"""Build the observatory's report: strength tables, frontiers, audits and plans,
as one JSON document (for the dashboard) and one Markdown file (for review)."""

from __future__ import annotations

import datetime
import math

from . import findings as findings_mod, frontier, stats
from .analysis import audit_prereg, best_strength, strength
from .records import Registry


def _n(x, nd=1, sign=True):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


FRONTIER_LABEL = {"frontier": "Pareto-optimal", "tied": "tied (not significant)", "dominated": "dominated",
                  "unmeasurable": "unmeasurable"}


def model_claims(mid: str, audits: list[dict]) -> list[dict]:
    """Verdicts of preregistered claims about this model. A difference claim counts for the
    model it found better (superiority over the other); the other model gets no verdict from it."""
    out = []
    for a in audits:
        for c in a["claims"]:
            d = c.get("detail", {})
            involved = mid in (d.get("a", {}).get("model"), d.get("b", {}).get("model"))
            if c["kind"] == "difference":
                if not involved or (c["verdict"] == "superiority" and d.get("winner") != mid):
                    continue
            elif d.get("b", {}).get("model") != mid:
                continue
            out.append({"protocol": a["id"], "claim": c["id"], "verdict": c["verdict"],
                        "label": d.get("label", c["verdict"]), "family": d.get("family"),
                        "vs": d.get("b", {}).get("reference")})
    return out


def model_verdict(claims: list[dict]) -> str:
    """One of superiority / non-inferiority / equivalence / inconclusive / failed / pending, or '' (no claim)."""
    prim = [c for c in claims if c.get("family") != "secondary"] or claims
    for v in ("superiority", "non-inferiority", "equivalence", "failed", "inconclusive", "pending"):
        if any(c["verdict"] == v for c in prim):
            return v
    return ""


def build(reg: Registry) -> dict:
    audits = [audit_prereg(reg, p) for p in sorted(reg.preregs.values(), key=lambda p: p.get("frozen_at") or "")]
    pairs = sorted({(o.reference, o.measure()) for o in reg.active_observations()})
    boards = []
    for ref, meas in pairs:
        pts = frontier.classify(frontier.points(reg, ref, measure=meas))
        if not pts:
            continue
        rows = []
        for p in sorted(pts, key=lambda p: (-p["size"])):
            m = reg.models[p["model"]]
            e = p["est"]
            s_all = {st: strength(reg.active_observations(), p["model"], ref, st, measure=meas)
                     for st in ("screening", "confirmation", "final")}
            mc = [c for c in model_claims(p["model"], audits) if c["vs"] in (None, ref)]
            rows.append({
                "model": p["model"], "label": p["label"], "size": p["size"], "size_exact": p["size_exact"],
                "params": m.params, "method": m.compression.get("method", ""),
                "allocation": m.compression.get("allocation", ""), "training": m.training.get("kind", ""),
                "history": m.training.get("history", []), "stage": p["stage"], "seeds": p["seeds"],
                "elo": _json(e.elo), "err": _json(e.err), "lo": _json(e.lo), "hi": _json(e.hi), "pairs": e.pairs,
                "summary_only": p["summary_only"], "conditions": p["conditions"],
                "frontier": p["frontier_status"], "frontier_label": FRONTIER_LABEL[p["frontier_status"]],
                "dominated_by": p["dominated_by"],
                "evidence": {"screening": "screening only", "exploratory": "screening only"}.get(p["stage"], f"fresh seeds ({p['stage']})"),
                "verdict": model_verdict(mc), "claims": mc,
                "by_stage": {st: ({"elo": _json(s.pooled.elo), "err": _json(s.pooled.err), "seeds": s.seeds}
                                  if s else None) for st, s in s_all.items()},
                "opponents": ref,
            })
        rm = reg.models.get(ref)
        boards.append({"reference": ref, "measure": meas, "reference_label": rm.label if rm else ref,
                       "reference_size": rm.size_bytes if rm else None, "rows": rows})
    order = {"equal nodes": 0, "equal time": 1, "equal memory": 2}
    size = {}
    for b in boards:
        size[b["reference"]] = max(size.get(b["reference"], 0), len(b["rows"]))
    boards.sort(key=lambda b: (-size[b["reference"]], b["reference"], order.get(b["measure"], 9)))
    plans = [{k: v for k, v in p.items()} for p in reg.plans.values()]
    return {"generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "models": len(reg.models), "observations": len(reg.active_observations()),
            "boards": boards, "audits": audits, "plans": plans,
            "findings": [findings_mod.evaluate(reg, f) for f in
                         sorted(reg.findings.values(), key=lambda f: (f.get("decided_at", ""), findings_mod.KINDS.index(f["kind"]), f["id"]))]}


def _json(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return round(x, 2) if isinstance(x, float) else x


def markdown(rep: dict) -> str:
    L = ["# Model Strength Observatory report", "",
         f"Generated {rep['generated_at']} from {rep['models']} models and {rep['observations']} observations. "
         "Elo is each model against the reference named in the heading, ± the 95% interval "
         "(pentanomial pairs). Stage = the strongest evidence available: final > confirmation > screening. "
         "Screening estimates of selected winners are biased upwards (they were picked for scoring well); "
         "a screening result is never shown as a verdict. Equal nodes (evaluation quality), equal time "
         "(practical strength) and equal memory (deployment efficiency) are separate sections and are never "
         "combined into one score. The frontier column is a Pareto classification only: it is not a claim "
         "that a model is as strong as the original.", ""]
    if rep.get("findings"):
        L += ["## Findings", "", "Conclusions accepted by a person. Where a finding has a check, its numbers are "
              "recomputed from the registry on every report; 'changed' or 'incomplete' means the evidence moved.", ""]
        for f in rep["findings"]:
            L += [f"### {f.get('title', f['id'])}", "",
                  f"**{f['kind']}** · check: {f['status']} · decided by {f['decided_by']} at {f['decided_at']}", "",
                  f.get("statement", ""), ""]
            for k, v in f.get("mismatch", {}).items():
                L.append(f"- recorded {k} = {v['recorded']}, registry now gives {v['now']}")
            if f.get("missing"):
                L.append(f"- evidence not in the registry: {', '.join(f['missing'])}")
            if f.get("consequence"):
                L += [f"Consequence: {f['consequence']}", ""]
            if f.get("evidence"):
                L += [f"Evidence: {f['evidence']}", ""]
    for b in rep["boards"]:
        L += [f"## Strength vs {b['reference_label']}: {b['measure']}", "",
              "| Model | Size | Method | Allocation | Evidence (seeds) | Elo | Pareto | Claim verdict |",
              "|---|---|---|---|---|---|---|---|"]
        for r in b["rows"]:
            size = f"{r['size'] / 1e6:.2f} MB" + ("" if r["size_exact"] else " (≤)")
            elo = "unmeasurable" if r["elo"] is None else (_n(r["elo"], 0) + (f" ± {r['err']:.0f}" if r["err"] is not None else " (no interval)"))
            fr = r["frontier_label"] + (f" (by {r['dominated_by']})" if r["dominated_by"] else "")
            verdict = "; ".join(f"{c['verdict']}: {c['label']}" for c in r["claims"]) or "—"
            L.append(f"| {r['label']} | {size} | {r['method']} | {r['allocation']} | {r['evidence']} "
                     f"({', '.join(map(str, r['seeds']))}) | {elo}{' †' if r['summary_only'] else ''} | {fr} | {verdict} |")
        if any(r["summary_only"] for r in b["rows"]):
            L += ["", "† summary figures copied from a report; counts not yet imported."]
        L.append("")
    L += ["## Statistical audit", ""]
    for a in rep["audits"]:
        L += [f"### {a['title'] or a['id']}", "", f"Protocol: `{a['path']}`, judged at the {a['stage']} stage.", ""]
        for f in a["findings"]:
            L.append(f"- **{f['level']}** {f['check']}: {f['text']}")
        L += ["", "| Claim | Kind | Family | Result | Verdict | Holm (within family) |", "|---|---|---|---|---|---|"]
        for c in a["claims"]:
            d = c["detail"]
            if c["kind"] == "difference" and "diff" in d:
                res = f"diff {_n(d['diff'])} vs threshold {d['threshold']:.1f}; per seed " + \
                      ", ".join(_n(v) for v in d.get("per_seed_diff", {}).values())
            elif "ci90" in d:
                res = f"Elo {_n(d['elo'])}, 90% CI {_n(d['ci90'][0])} .. {_n(d['ci90'][1])}, margin ±{d['margin']}"
            elif "lo" in d:
                res = f"Elo {_n(d['elo'])} [{_n(d['lo'])}, {_n(d['hi'])}] vs {d['threshold']:+g}"
            else:
                res = "no data yet"
            h = d.get("holm")
            holm = "" if not h else f"p_adj {h['p_adj']:.4f} of {h['family_size']} ({'survives' if h['survives'] else 'does not survive'})"
            lab = d.get("label")
            L.append(f"| {c['statement'] or c['id']} | {c['kind']} | {d.get('family', '')} | {res} | "
                     f"**{c['verdict']}**{(': ' + lab) if lab and lab != c['verdict'] else ''} | {holm} |")
        L.append("")
        for c in a["claims"]:
            notes = [f for f in c["findings"] if f["level"] in ("warn", "fail")]
            for f in notes:
                L.append(f"- {c['id']}: **{f['level']}** {f['check']}: {f['text']}")
        L.append("")
    if rep["plans"]:
        L += ["## Registered plans (not run)", ""]
        for p in rep["plans"]:
            L += [f"- **{p.get('title', p['id'])}** (`{p['_path']}`): {p.get('status', '')}"]
        L.append("")
    return "\n".join(L)
