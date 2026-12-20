import json, math, glob
def pool(rs):
    # pooled pentanomial from candidate's POV (fastchess ptnml is ref's POV -> reverse)
    p = [sum(r["ptnml"][::-1][i] for r in rs) for i in range(5)]
    n = sum(p); sc = [0, .25, .5, .75, 1]
    mu = sum(pi * s for pi, s in zip(p, sc)) / n
    var = sum(pi * (s - mu) ** 2 for pi, s in zip(p, sc)) / n
    se = math.sqrt(var / n)
    el = lambda x: -400 * math.log10(1 / x - 1)
    lo, hi = el(mu - 1.96 * se), el(mu + 1.96 * se)
    return {"elo": round(el(mu), 1), "lo": round(lo, 1), "hi": round(hi, 1), "pairs": n, "ptnml_cand": p,
            "se_elo": round((hi - lo) / 3.92, 2)}
out = {}
for n in ("S25", "S25h", "S0"):
    rs = [json.load(open(f"/tmp/p4/confirm/{n}-{s}/result.json")) for s in (840001, 840002)]
    out[n] = {"per_seed": {s: {"elo": r["elo_cand_vs_ref"], "err": r["elo_err"]} for s, r in zip((840001, 840002), rs)},
              "pooled": pool(rs)}
for n in ("S25", "S25h"):
    a, c = out[n]["pooled"], out["S0"]["pooled"]
    d = a["elo"] - c["elo"]; se = math.hypot(a["se_elo"], c["se_elo"])
    out[n]["vs_control"] = {"diff": round(d, 1), "threshold": round(1.96 * se, 1)}
    out[n]["stronger_than_D1"] = a["lo"] > 0 and all(v["elo"] > 0 for v in out[n]["per_seed"].values())
out["S0"]["stronger_than_D1"] = out["S0"]["pooled"]["lo"] > 0 and all(v["elo"] > 0 for v in out["S0"]["per_seed"].values())
print(json.dumps(out, indent=1)); json.dump(out, open("/tmp/p4/confirm.json", "w"), indent=1)
