"""Build the observatory's report: strength tables, frontiers, audits and plans,
as one JSON document (for the dashboard) and one Markdown file (for review)."""

from __future__ import annotations

import datetime
import math

from . import frontier, stats
from .analysis import audit_prereg, best_strength, strength
from .records import Registry


def _n(x, nd=1, sign=True):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def model_status(mid: str, audits: list[dict], stage: str | None) -> str:
    """screening / measured on fresh seeds, or a claim verdict where a claim names the model."""
    verdicts = []
    for a in audits:
        for c in a["claims"]:
            d = c.get("detail", {})
            if c["kind"] == "difference":
                if mid not in (d.get("a", {}).get("model"), d.get("b", {}).get("model")):
                    continue
                if c["verdict"] == "confirmed":
                    winner = d["b"]["model"] if d.get("diff", 0) > 0 else d["a"]["model"]
                    verdicts.append("confirmed" if winner == mid else "failed")
                else:
                    verdicts.append(c["verdict"])
            elif d.get("b", {}).get("model") == mid:
                verdicts.append(c["verdict"])
    for v in ("confirmed", "failed", "inconclusive", "pending"):
        if v in verdicts:
            return v
    return {"screening": "screening", "exploratory": "screening"}.get(stage, f"measured ({stage})" if stage else "no data")


def build(reg: Registry) -> dict:
    audits = [audit_prereg(reg, p) for p in sorted(reg.preregs.values(), key=lambda p: p.get("frozen_at") or "")]
    refs = sorted({o.reference for o in reg.active_observations()})
    boards = []
    for ref in refs:
        pts = frontier.classify(frontier.points(reg, ref))
        rows = []
        for p in sorted(pts, key=lambda p: (-p["size"])):
            m = reg.models[p["model"]]
            e = p["est"]
            s_all = {st: strength(reg.active_observations(), p["model"], ref, st)
                     for st in ("screening", "confirmation", "final")}
            rows.append({
                "model": p["model"], "label": p["label"], "size": p["size"], "size_exact": p["size_exact"],
                "params": m.params, "method": m.compression.get("method", ""),
                "allocation": m.compression.get("allocation", ""), "training": m.training.get("kind", ""),
                "history": m.training.get("history", []), "stage": p["stage"], "seeds": p["seeds"],
                "elo": _json(e.elo), "err": _json(e.err), "lo": _json(e.lo), "hi": _json(e.hi), "pairs": e.pairs,
                "summary_only": p["summary_only"], "conditions": p["conditions"],
                "frontier": p["frontier_status"], "dominated_by": p["dominated_by"],
                "status": model_status(p["model"], audits, p["stage"]),
                "by_stage": {st: ({"elo": _json(s.pooled.elo), "err": _json(s.pooled.err), "seeds": s.seeds}
                                  if s else None) for st, s in s_all.items()},
                "opponents": ref,
            })
        rm = reg.models.get(ref)
        boards.append({"reference": ref, "reference_label": rm.label if rm else ref,
                       "reference_size": rm.size_bytes if rm else None, "rows": rows})
    boards.sort(key=lambda b: -len(b["rows"]))
    plans = [{k: v for k, v in p.items()} for p in reg.plans.values()]
    return {"generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "models": len(reg.models), "observations": len(reg.active_observations()),
            "boards": boards, "audits": audits, "plans": plans}


def _json(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return round(x, 2) if isinstance(x, float) else x


def markdown(rep: dict) -> str:
    L = ["# Model Strength Observatory report", "",
         f"Generated {rep['generated_at']} from {rep['models']} models and {rep['observations']} observations. "
         "Elo is each model against the reference named in the heading, ± the 95% interval "
         "(pentanomial pairs). Stage = the strongest evidence available: final > confirmation > screening. "
         "Screening estimates of selected winners are biased upwards (they were picked for scoring well).", ""]
    for b in rep["boards"]:
        L += [f"## Strength vs {b['reference_label']}", "",
              "| Model | Size | Method | Allocation | Stage (seeds) | Elo | Frontier | Status |",
              "|---|---|---|---|---|---|---|---|"]
        for r in b["rows"]:
            size = f"{r['size'] / 1e6:.2f} MB" + ("" if r["size_exact"] else " (≤)")
            elo = "unmeasurable" if r["elo"] is None else (_n(r["elo"], 0) + (f" ± {r['err']:.0f}" if r["err"] is not None else " (no interval)"))
            fr = r["frontier"] + (f" (by {r['dominated_by']})" if r["dominated_by"] else "")
            L.append(f"| {r['label']} | {size} | {r['method']} | {r['allocation']} | {r['stage']} "
                     f"({', '.join(map(str, r['seeds']))}) | {elo}{' †' if r['summary_only'] else ''} | {fr} | {r['status']} |")
        L += ["", "† summary figures copied from a report; counts not yet imported.", ""]
    L += ["## Statistical audit", ""]
    for a in rep["audits"]:
        L += [f"### {a['title'] or a['id']}", "", f"Protocol: `{a['path']}`, judged at the {a['stage']} stage.", ""]
        for f in a["findings"]:
            L.append(f"- **{f['level']}** {f['check']}: {f['text']}")
        L += ["", "| Claim | Kind | Result | Verdict | Holm |", "|---|---|---|---|---|"]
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
            holm = "" if not h else f"p_adj {h['p_adj']:.4f} ({'survives' if h['survives'] else 'does not survive'})"
            L.append(f"| {c['statement'] or c['id']} | {c['kind']} | {res} | **{c['verdict']}** | {holm} |")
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
