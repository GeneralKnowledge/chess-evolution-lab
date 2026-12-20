"""Strength estimates per model, and the statistical audit of preregistered claims."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import stats
from .records import EVIDENCE_RANK, Observation, Registry


@dataclass
class Strength:
    model: str
    reference: str
    stage: str
    conditions: str
    per_seed: dict                      # seed -> EloEstimate
    pooled: stats.EloEstimate
    observations: list
    summary_only: bool

    @property
    def seeds(self):
        return sorted(self.per_seed) if self.per_seed else sorted(
            {s for o in self.observations for s in o.all_seeds()})

    def as_dict(self):
        return {"model": self.model, "reference": self.reference, "stage": self.stage,
                "measure": self.conditions.split("|")[0],
                "conditions": self.conditions, "seeds": self.seeds,
                "per_seed": {str(k): v.as_dict() for k, v in self.per_seed.items()},
                "pooled": self.pooled.as_dict(), "summary_only": self.summary_only,
                "observations": [o.id for o in self.observations]}


def strength(obs: list[Observation], model: str, reference: str, stage: str,
             seeds: list | None = None, measure: str | None = "equal nodes") -> Strength | None:
    """Pool one model's results against one reference at one evidence stage.
    Pentanomial counts are added across seeds (as the chess lab pools); a summary-only
    observation is used as given. Results under different conditions are never pooled:
    the most common condition set wins and the others are left out."""
    rows = [o for o in obs if o.model == model and o.reference == reference and o.stage == stage
            and (measure is None or o.measure() == measure)]
    if seeds is not None:
        rows = [o for o in rows if set(o.all_seeds()) <= set(seeds)]
    if not rows:
        return None
    by_cond: dict = {}
    for o in rows:
        by_cond.setdefault(o.condition_key(), []).append(o)
    cond, rows = max(by_cond.items(), key=lambda kv: len(kv[1]))
    counted = [o for o in rows if o.ptnml is not None]
    if counted:
        per_seed: dict = {}
        for o in counted:
            for s in o.all_seeds():
                per_seed.setdefault(s, []).append(o.ptnml)
        per_seed_est = {s: stats.pentanomial(stats.pool(ps)) for s, ps in per_seed.items()}
        pooled = stats.pentanomial(stats.pool([o.ptnml for o in counted]))
        return Strength(model, reference, stage, cond, per_seed_est, pooled, counted, False)
    o = max(rows, key=lambda r: len(r.all_seeds()))
    per = {int(k): stats.from_summary(v, math.inf) for k, v in (o.per_seed_elo or {}).items()}
    return Strength(model, reference, stage, cond, per, o.estimate(), [o], True)


def best_strength(reg: Registry, model: str, reference: str, measure: str = "equal nodes") -> Strength | None:
    """The most advanced evidence stage available (final > confirmation > screening)."""
    obs = reg.active_observations()
    for stage in sorted(EVIDENCE_RANK, key=EVIDENCE_RANK.get, reverse=True):
        s = strength(obs, model, reference, stage, measure=measure)
        if s:
            return s
    return None


# --- audit -------------------------------------------------------------------------

PASS, WARN, FAIL, INFO = "pass", "warn", "fail", "info"

# Claim verdicts. "equivalence" exists only for protocols that ask for it (two one-sided tests);
# a non-inferiority pass is never reported as equivalence.
VERDICTS = ("superiority", "non-inferiority", "equivalence", "inconclusive", "failed", "pending")
POSITIVE = ("superiority", "non-inferiority", "equivalence")


def _set(res, verdict, label=None):
    res.verdict = verdict
    if label:
        res.detail["label"] = label


@dataclass
class Finding:
    level: str
    check: str
    text: str

    def as_dict(self):
        return {"level": self.level, "check": self.check, "text": self.text}


@dataclass
class ClaimResult:
    id: str
    kind: str
    statement: str
    verdict: str                 # one of VERDICTS
    detail: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)
    p: float | None = None

    def as_dict(self):
        return {"id": self.id, "kind": self.kind, "statement": self.statement, "verdict": self.verdict,
                "p": self.p, "detail": self.detail, "findings": [f.as_dict() for f in self.findings]}


def _fmt(x, sign=True):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    return f"{x:+.1f}" if sign else f"{x:.1f}"


def audit_prereg(reg: Registry, pre: dict) -> dict:
    """Check one preregistration: seed separation, timing, completeness, each claim's own
    rule, per-seed consistency, and a multiple-comparison correction over its claims."""
    findings: list[Finding] = []
    seeds = pre.get("seeds", {})
    scr, conf, fin = (set(seeds.get(k, [])) for k in ("screening", "confirmation", "final"))
    stage = pre.get("stage", "confirmation")
    test_seeds = {"confirmation": conf, "final": fin}.get(stage, conf)
    ref = pre["reference"]
    obs = reg.active_observations()
    claim_models = set()
    for c in pre.get("claims", []):
        for k in ("a", "b"):
            if c.get(k):
                for st in ("screening", "confirmation", "final"):
                    claim_models.update(resolve(reg.models, obs, c[k], c.get("reference", ref), st))

    # 1. seed separation
    overlap = [(x, y, sorted(s1 & s2)) for (x, s1), (y, s2) in
               [(("screening", scr), ("confirmation", conf)), (("screening", scr), ("final", fin)),
                (("confirmation", conf), ("final", fin))] if s1 & s2]
    if overlap:
        for x, y, ss in overlap:
            findings.append(Finding(FAIL, "seed-separation", f"{x} and {y} seeds overlap: {ss}"))
    else:
        findings.append(Finding(PASS, "seed-separation",
                                f"screening {sorted(scr)}, confirmation {sorted(conf)} and final {sorted(fin)} are disjoint"))
    leaks = []
    for o in obs:
        if o.model not in claim_models:
            continue
        s = set(o.all_seeds())
        if o.stage == "screening" and s & (conf | fin):
            leaks.append(f"{o.id} is screening but uses reserved seeds {sorted(s & (conf | fin))}")
        if o.stage == "confirmation" and not s <= conf:
            leaks.append(f"{o.id} is confirmation but uses seeds {sorted(s - conf)} outside the confirmation set")
        if o.stage != "final" and s & fin:
            leaks.append(f"{o.id} touched final seeds {sorted(s & fin)} before the final stage")
    findings += [Finding(FAIL, "seed-separation", t) for t in leaks] or [
        Finding(PASS, "seed-separation", "no claim model's results use a seed outside its stage")]

    # 2. frozen before the data it judges
    frozen = pre.get("frozen_at")
    times = sorted(o.time for o in obs if o.model in claim_models and o.stage == stage and o.time)
    if not frozen:
        findings.append(Finding(FAIL, "preregistration", "no frozen_at time: the claims are post hoc"))
    elif times and times[0] < frozen:
        findings.append(Finding(FAIL, "preregistration",
                                f"frozen {frozen} but {stage} data exists from {times[0]}: post hoc"))
    elif times:
        findings.append(Finding(PASS, "preregistration", f"frozen {frozen}, before the first {stage} result ({times[0]})"))
    else:
        findings.append(Finding(INFO, "preregistration", f"frozen {frozen}; {stage} results carry no timestamps to compare"))
    if pre.get("frozen_commit"):
        findings.append(Finding(INFO, "preregistration", f"protocol recorded in commit {pre['frozen_commit']}"))

    # 3. claims (group-sequential protocols are judged at the latest look whose seeds are all in)
    looks = pre.get("looks")
    if looks:
        have = {s for o in obs if o.model in claim_models and o.stage == stage for s in o.all_seeds()}
        cum, chosen = [], None
        for i, lk in enumerate(looks):
            cum = cum + list(lk["after_seeds"])
            if set(cum) <= have:
                chosen = (i + 1, list(cum))
        if chosen:
            test_seeds = set(chosen[1])
            findings.append(Finding(INFO, "looks", f"judged at look {chosen[0]} of {len(looks)} (seeds {chosen[1]})"))
        else:
            test_seeds = set(looks[0]["after_seeds"])
            findings.append(Finding(INFO, "looks", f"look 1 not complete yet (needs seeds {sorted(test_seeds)})"))
    results = [evaluate_claim(obs, c, ref, stage, test_seeds, pre, reg.models) for c in pre.get("claims", [])]

    # 4. multiple comparisons: Holm within each declared family of this protocol, never across
    #    protocols. A claim's family is its "family" field, else "primary" (or "secondary" if marked
    #    secondary). Holm decides a verdict only for the primary family of a protocol that names it.
    alpha = pre.get("alpha", 0.05)
    correction = pre.get("multiple_comparisons", "none")
    fam_of = {c["id"]: c.get("family") or ("secondary" if c.get("secondary") else "primary")
              for c in pre.get("claims", [])}
    families: dict = {}
    for r in results:
        r.detail["family"] = fam_of[r.id]
        if r.p is not None:
            families.setdefault(fam_of[r.id], {})[r.id] = r.p
    mc = {"required": correction, "families": {}}
    for fam, pv in sorted(families.items()):
        mc["families"][fam] = len(pv)
        if len(pv) < 2:
            continue
        h, bh = stats.holm(pv, alpha), stats.benjamini_hochberg(pv, alpha)
        decides = correction == "holm" and fam == "primary"
        for r in results:
            if r.id not in h:
                continue
            r.detail["holm"] = {"p_adj": round(h[r.id]["p_adj"], 5), "survives": h[r.id]["reject"],
                                "family": fam, "family_size": len(pv)}
            r.detail["bh"] = {"q": round(bh[r.id]["p_adj"], 5), "survives": bh[r.id]["reject"]}
            if r.verdict in POSITIVE:
                if h[r.id]["reject"]:
                    r.findings.append(Finding(PASS, "multiple-comparisons",
                                              f"survives Holm within the {fam} family of {len(pv)} claims "
                                              f"(adjusted p {h[r.id]['p_adj']:.4f})"))
                else:
                    r.findings.append(Finding(FAIL if decides else WARN, "multiple-comparisons",
                                              f"does not survive Holm within the {fam} family of {len(pv)} claims "
                                              f"(adjusted p {h[r.id]['p_adj']:.4f})"))
                    if decides:
                        _set(r, "inconclusive", r.detail.get("label_if_not_shown") or "not demonstrated after Holm")
    if correction == "none" and any(len(v) >= 2 for v in families.values()):
        findings.append(Finding(INFO, "multiple-comparisons",
                                "the protocol names no correction; Holm within each of its declared families "
                                f"({', '.join(f'{k}: {len(v)} claims' for k, v in sorted(families.items()))}) is reported alongside"))
    return {"id": pre["id"], "title": pre.get("title", ""), "path": pre.get("_path"), "stage": stage,
            "findings": [f.as_dict() for f in findings], "claims": [r.as_dict() for r in results],
            "multiple_comparisons": mc}


def _get_path(d, path):
    for part in path.split("."):
        if not isinstance(d, dict) or part not in d:
            return None
        d = d[part]
    return d


def resolve(reg_models: dict, obs, spec, ref: str, stage: str) -> list[str]:
    """A claim names a model by id, or by {"select": {"compression.allocation": ..., ...}}:
    the models whose card matches every key AND that have results at this stage. A selector
    lets a protocol frozen before the candidates were known name 'the finalist of X'."""
    if isinstance(spec, str):
        return [spec]
    sel = spec["select"]
    have = {o.model for o in obs if o.reference == ref and o.stage == stage}
    return sorted(mid for mid, m in reg_models.items() if mid in have and all(
        _get_path(m.__dict__, k) == v for k, v in sel.items()))


def evaluate_claim(obs, c: dict, ref: str, stage: str, test_seeds: set, pre: dict, models=None) -> ClaimResult:
    kind = c["kind"]
    ref = c.get("reference", ref)     # e.g. a shared-opponent check against another opponent
    res = ClaimResult(c["id"], kind, c.get("statement", ""), "pending")
    names = {}
    for k in ("a", "b"):
        if not c.get(k):
            continue
        found = resolve(models or {}, obs, c[k], ref, stage)
        if len(found) > 1:
            res.findings.append(Finding(FAIL, "claim", f"{k} matches several models {found}: the protocol is ambiguous"))
            return res
        if not found:
            res.findings.append(Finding(INFO, "completeness", f"no {stage} results yet for {k}"))
            return res
        names[k] = found[0]
    meas = c.get("measure", pre.get("measure", "equal nodes"))
    res.detail["measure"] = meas
    sb = strength(obs, names["b"], ref, stage, sorted(test_seeds), meas)
    sa = strength(obs, names["a"], ref, stage, sorted(test_seeds), meas) if c.get("a") else None
    need = [s for s in ([sb] + ([sa] if c.get("a") else []))]
    if any(s is None for s in need):
        res.findings.append(Finding(INFO, "completeness", f"no {stage} results yet"))
        return res
    for s in need:
        missing = sorted(test_seeds - set(s.seeds))
        if missing:
            res.findings.append(Finding(INFO, "completeness", f"{s.model}: seeds {missing} still missing"))
            return res
        cons = stats.seed_consistency(s.per_seed) if not s.summary_only else None
        if cons and cons.p is not None:
            lvl = WARN if cons.p < 0.05 else PASS
            res.findings.append(Finding(lvl, "seed-consistency",
                                        f"{s.model}: per-seed Elo {', '.join(_fmt(e) for e in cons.elos)}; "
                                        f"Cochran Q p={cons.p:.3f}" + (" (seeds disagree beyond chance)" if lvl == WARN else "")))
        elif s.summary_only:
            res.findings.append(Finding(INFO, "seed-consistency",
                                        f"{s.model}: per-seed counts not imported; only per-seed point values "
                                        f"{', '.join(_fmt(e.elo) for e in s.per_seed.values())}"))
    res.detail["b"] = sb.as_dict()
    if sa:
        res.detail["a"] = sa.as_dict()
    if any(s.summary_only for s in need):
        res.findings.append(Finding(WARN, "evidence", "summary-only figures (copied from a report); counts and "
                                    "opening-level pairing not available until the full results are imported"))

    if kind == "difference":
        _difference(res, c, sa, sb)
    elif kind == "superiority":
        _superiority(res, c, sb)
    elif kind in ("equivalence", "non_inferiority"):
        _equivalence(res, c, sb, kind)
    else:
        res.findings.append(Finding(FAIL, "claim", f"unknown claim kind {kind}"))
    return res


def _paired_or_unpaired(sa: Strength, sb: Strength):
    pa = {(s, k): v for o in sa.observations if o.pairs for s in o.all_seeds() for k, v in o.pairs.items()}
    pb = {(s, k): v for o in sb.observations if o.pairs for s in o.all_seeds() for k, v in o.pairs.items()}
    if len(set(pa) & set(pb)) >= 2:
        return stats.paired_diff(pa, pb)
    return stats.unpaired_diff(sa.pooled, sb.pooled)


def _difference(res, c, sa: Strength, sb: Strength):
    """E1-style: b - a exceeds `z` x combined se AND has the same sign on every seed."""
    z = c.get("z", stats.Z95)
    d = stats.unpaired_diff(sa.pooled, sb.pooled)   # the frozen rule uses independent errors
    thr = z * d.se
    per = {}
    for s in sorted(set(sa.per_seed) & set(sb.per_seed)):
        per[s] = sb.per_seed[s].elo - sa.per_seed[s].elo
    # heterogeneity of the per-seed differences (do the seeds agree on the size, not just the sign?)
    if len(per) >= 2:
        k = len(per)
        exact = all(math.isfinite(sa.per_seed[s].se) and math.isfinite(sb.per_seed[s].se) for s in per)
        per_est = {}
        for s, v in per.items():
            se = (math.hypot(sa.per_seed[s].se, sb.per_seed[s].se) if exact else d.se * math.sqrt(k))
            per_est[s] = stats.from_summary(v, stats.Z95 * se)
        cons = stats.seed_consistency(per_est)
        if cons.p is not None:
            approx = "" if exact else " (per-seed errors approximated from the pooled one, equal pairs per seed)"
            lvl = WARN if cons.p < 0.05 else PASS
            res.detail["seed_heterogeneity"] = {"q": round(cons.q, 3), "p": round(cons.p, 4), "exact": exact}
            res.findings.append(Finding(lvl, "seed-consistency",
                                        f"per-seed differences {', '.join(_fmt(v) for v in per.values())}: "
                                        f"Cochran Q p={cons.p:.3f}{approx}"
                                        + ("; the seeds agree on the sign but not on the size" if lvl == WARN else "")))
    signs = {math.copysign(1, v) for v in per.values()}
    same = len(signs) == 1 and next(iter(signs)) == math.copysign(1, d.diff)
    direction = c.get("direction", "either")
    passes_mag = abs(d.diff) > thr and (direction == "either" or (direction == "b_better") == (d.diff > 0))
    res.p = d.p
    res.detail.update({"diff": round(d.diff, 2), "threshold": round(thr, 2), "z": round(d.z, 3), "p": round(d.p, 5),
                       "per_seed_diff": {str(k): round(v, 2) for k, v in per.items()}, "method": d.note})
    if passes_mag and same:
        winner = sb.model if d.diff > 0 else sa.model
        res.detail["winner"] = winner
        _set(res, "superiority", f"{winner} confirmed better")
        res.findings.append(Finding(PASS, "threshold", f"diff {_fmt(d.diff)} > {thr:.1f} and the same sign on all "
                                    f"{len(per)} seeds"))
    else:
        why = []
        if not passes_mag:
            why.append(f"|diff| {abs(d.diff):.1f} <= threshold {thr:.1f}" if abs(d.diff) <= thr else "wrong direction")
        if not same:
            why.append("seeds disagree in sign")
        ruled_out = direction != "either" and (
            (direction == "b_better" and d.diff + thr < 0) or (direction == "a_better" and d.diff - thr > 0))
        _set(res, "failed" if ruled_out else "inconclusive",
             "claimed direction ruled out" if ruled_out else "no difference demonstrated")
        res.findings.append(Finding(INFO, "threshold", "; ".join(why)))
    try:
        pd = _paired_or_unpaired(sa, sb)
        if pd.paired:
            res.detail["paired"] = pd.as_dict()
            res.findings.append(Finding(INFO, "paired", f"opening-paired diff {_fmt(pd.diff)} ± {pd.err:.1f} "
                                        "(reported; the frozen rule decides)"))
        else:
            res.findings.append(Finding(INFO, "paired", "no opening-level pairs imported; the combined error treats the "
                                        "two candidates as independent, which is conservative when openings were shared"))
    except ValueError:
        pass


def _superiority(res, c, sb: Strength):
    thr = c.get("threshold_elo", 0.0)
    z = c.get("z", stats.Z95)            # e.g. 2.178 = Pocock boundary for two looks
    e0 = sb.pooled
    lo, hi = e0.elo - z * e0.se, e0.elo + z * e0.se
    e = stats.EloEstimate(e0.elo, lo, hi, e0.pairs, e0.ptnml, e0.score, e0.method)
    res.p = stats.p_two_sided((e.elo - thr) / e0.se) if e0.se > 0 and math.isfinite(e0.se) else None
    signs_ok = all(v.elo > thr for v in sb.per_seed.values())
    res.detail.update({"elo": round(e.elo, 2), "lo": round(e.lo, 2), "hi": round(e.hi, 2), "threshold": thr,
                       "z": round(z, 3)})
    res.detail["label_if_not_shown"] = "not demonstrated"
    if e.lo > thr and signs_ok:
        _set(res, "superiority", "stronger: confirmed")
        res.findings.append(Finding(PASS, "threshold", f"lower bound (z={z:.3f}) {_fmt(e.lo)} > {thr:+g} and every seed above it"))
    elif e.hi < thr:
        _set(res, "failed", "weaker: ruled out at the threshold")
        res.findings.append(Finding(INFO, "threshold", f"95% upper bound {_fmt(e.hi)} < {thr:+g}: improvement ruled out"))
    else:
        _set(res, "inconclusive", "not demonstrated")
        res.findings.append(Finding(INFO, "threshold", f"interval {_fmt(e.lo)} .. {_fmt(e.hi)} includes {thr:+g}"
                                    + ("" if signs_ok else "; not every seed above the threshold")
                                    + ". Not demonstrated is not evidence of no effect"
                                    + (f" ({c['power_note']})" if c.get("power_note") else "")))


def _equivalence(res, c, sb: Strength, kind):
    m = abs(c["margin_elo"])
    e = sb.pooled
    if kind == "non_inferiority" and "z" in c:
        # a protocol may define non-inferiority with its own interval (e.g. the two-sided 95% lower end)
        z = c["z"]
        lo = e.elo - z * e.se
        seeds_ok = (not c.get("seeds_above_margin")) or all(v.elo > -m for v in sb.per_seed.values())
        res.p = stats.norm_sf((e.elo + m) / e.se) if e.se > 0 else None
        res.detail.update({"elo": round(e.elo, 2), "lo": round(lo, 2), "hi": round(e.elo + z * e.se, 2),
                           "threshold": -m, "z": round(z, 3)})
        if lo > -m and seeds_ok:
            _set(res, "non-inferiority", f"not measurably weaker within -{m:g} Elo (not equivalence)")
            res.findings.append(Finding(PASS, "threshold", f"lower end (z={z:.2f}) {_fmt(lo)} > -{m:g}"
                                        + (" and every seed above -%g" % m if c.get("seeds_above_margin") else "")))
        elif e.elo + z * e.se < -m:
            _set(res, "failed", f"weaker by more than {m:g} Elo")
            res.findings.append(Finding(INFO, "threshold", f"upper end {_fmt(e.elo + z * e.se)} < -{m:g}: weaker by more than the margin"))
        else:
            _set(res, "inconclusive", f"not shown to be within -{m:g} Elo")
            res.findings.append(Finding(INFO, "threshold", f"interval {_fmt(lo)} .. {_fmt(e.elo + z * e.se)} reaches below -{m:g}"
                                        + ("" if seeds_ok else "; a seed is below the margin")
                                        + "; not finding a difference is not equivalence"))
        return
    t = stats.tost(e.elo, e.se, m)
    res.p = t.p_tost
    res.detail.update({"elo": round(e.elo, 2), "ci90": [round(t.lo90, 2), round(t.hi90, 2)], "margin": m,
                       "p_tost": round(t.p_tost, 5)})
    ok = t.equivalent if kind == "equivalence" else t.non_inferior
    if ok:
        _set(res, "equivalence" if kind == "equivalence" else "non-inferiority",
             f"equivalent within ±{m:g} Elo" if kind == "equivalence" else f"not measurably weaker within -{m:g} Elo (not equivalence)")
        res.findings.append(Finding(PASS, "threshold", f"90% interval {_fmt(t.lo90)} .. {_fmt(t.hi90)} inside "
                                    + (f"±{m:g}" if kind == "equivalence" else f"> -{m:g}")))
    elif (kind == "equivalence" and (t.lo90 >= m or t.hi90 <= -m)) or (kind == "non_inferiority" and t.hi90 <= -m):
        _set(res, "failed", "outside the margin")
        res.findings.append(Finding(INFO, "threshold", f"90% interval {_fmt(t.lo90)} .. {_fmt(t.hi90)} lies outside the margin"))
    else:
        _set(res, "inconclusive", "not shown within the margin")
        res.findings.append(Finding(INFO, "threshold", f"90% interval {_fmt(t.lo90)} .. {_fmt(t.hi90)} crosses the margin ±{m:g}"))
