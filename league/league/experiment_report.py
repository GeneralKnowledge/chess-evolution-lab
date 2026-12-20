"""Report for the diagnostic training experiment (ideas/EXPERIMENT.md): gate per arm with Holm.

python -m league.experiment_report --standings standings.json --tier tier.json [--spsa arm-s.json] > report.md

Head to head vs D0: one-sided p = 1 - LOS (pentanomial), Holm across the 3 arms at 0.025 per
condition (the same as a 95% two-sided lower bound above 0). Against SF18: the arm's Elo minus
D0's, standard errors combined; "not worse" = the difference's 95% upper bound is above 0.
Gate: an arm counts as an improvement only if it passes head to head under BOTH conditions and
is not worse against SF18 under both.
"""

from __future__ import annotations

import json
import math

ARMS = ("exp-s", "exp-v", "exp-sv")
NAMES = {"exp-s": "S (search)", "exp-v": "V (evaluation)", "exp-sv": "SV (both)", "exp-d0": "D0"}
COND = (("equal_nodes", "n2048"), ("equal_time", "tc5+0.05"))


def _se(e):
    return (e["elo_hi"] - e["elo_lo"]) / 3.92


def holm(ps: dict, alpha: float) -> dict:
    order = sorted(ps, key=ps.get)
    out, ok = {}, True
    for i, k in enumerate(order):
        ok = ok and ps[k] <= alpha / (len(order) - i)
        out[k] = ok
    return out


def report(st: dict, tier: dict | None = None, spsa: dict | None = None) -> str:
    L = ["# Diagnostic training experiment 1: results", ""]
    gate = {a: True for a in ARMS}
    for cond, lvl in COND:
        L += [f"## {cond} ({lvl})", "",
              "| arm | vs | score | Elo [95%] | as white / as black (W-D-L) | one-sided p | Holm pass |",
              "|---|---|---|---|---|---|---|"]
        ps = {}
        for a in ARMS:
            k = f"{a}|exp-d0|{cond}|{lvl}"
            if k in st:
                ps[a] = max(0.0, 1 - st[k]["elo"]["los"])
        h = holm(ps, 0.025) if ps else {}
        for a in ARMS:
            for opp in ("exp-d0", "sf18"):
                k = f"{a}|{opp}|{cond}|{lvl}"
                if k not in st:
                    L.append(f"| {NAMES[a]} | {opp} | not run | | | | |")
                    if opp == "exp-d0":
                        gate[a] = False
                    continue
                e = st[k]["elo"]
                w, b = st[k]["white"], st[k]["black"]
                pp = f"{ps[a]:.3g}" if opp == "exp-d0" else ""
                hp = ("yes" if h.get(a) else "no") if opp == "exp-d0" else ""
                L.append(f"| {NAMES[a]} | {NAMES.get(opp, opp)} | {e['wins'] + e['draws'] / 2:g}/{e['games']} | "
                         f"{e['elo']:+.0f} [{e['elo_lo']:+.0f}, {e['elo_hi']:+.0f}] | "
                         f"{'-'.join(map(str, w))} / {'-'.join(map(str, b))} | {pp} | {hp} |")
            if not h.get(a):
                gate[a] = False
        k0 = f"exp-d0|sf18|{cond}|{lvl}"
        if k0 in st:
            e0 = st[k0]["elo"]
            L += ["", f"D0 vs SF18: {e0['wins'] + e0['draws'] / 2:g}/{e0['games']}, "
                      f"{e0['elo']:+.0f} [{e0['elo_lo']:+.0f}, {e0['elo_hi']:+.0f}].", "",
                  "| arm | Elo vs SF18 minus D0's [95%] | not worse |", "|---|---|---|"]
            for a in ARMS:
                k = f"{a}|sf18|{cond}|{lvl}"
                if k not in st:
                    gate[a] = False
                    continue
                e = st[k]["elo"]
                if math.isinf(e["elo"]) or math.isinf(e0["elo"]):
                    L.append(f"| {NAMES[a]} | n/a | n/a |")
                    gate[a] = False
                    continue
                d = e["elo"] - e0["elo"]
                se = math.hypot(_se(e), _se(e0))
                nw = d + 1.96 * se > 0
                gate[a] = gate[a] and nw
                L.append(f"| {NAMES[a]} | {d:+.0f} [{d - 1.96 * se:+.0f}, {d + 1.96 * se:+.0f}] | {'yes' if nw else 'no'} |")
        else:
            gate = {a: False for a in ARMS}
        L.append("")
    L += ["## Gate", "", "| arm | improvement (both conditions, Holm, not worse vs SF18) |", "|---|---|"]
    L += [f"| {NAMES[a]} | {'PASS' if gate[a] else 'not demonstrated'} |" for a in ARMS]
    if tier:
        L += ["", "## Held-out library tier (diagnostic only, never promotes)", "",
              "Share of held-out positions where the arm, at D1's own node budget with a fresh hash, plays the "
              "labelled better move. `C` = ambiguous positions (calibration: a rise there is drift, not learning).", "",
              "| arm | all labels | evaluation | search_selection | search_budget | C (calibration) |", "|---|---|---|---|---|---|"]
        for arm, v in tier.items():
            cell = lambda x: f"{v[x]['hit']:.1%} (n {v[x]['n']})" if x in v else ""
            L.append(f"| {arm} | {cell('all_labels')} | {cell('evaluation')} | {cell('search_selection')} | "
                     f"{cell('search_budget')} | {cell('C')} |")
    if spsa:
        L += ["", "## Arm S tuning", "",
              f"SPSA seed {spsa['seed']}, {spsa['iters']} iterations, step scale {spsa.get('a_step')}. Training objective "
              f"(hit rate on {spsa['train_items']} train items): {spsa['default']['J']:.1%} at SF18 defaults, "
              f"{spsa['tuned']['J']:.1%} tuned.", "",
              "| margin | SF18 | tuned |", "|---|---|---|"]
        L += [f"| {k} | {spsa['defaults'][k]} | {v} |" for k, v in spsa["params"].items()]
    return "\n".join(L) + "\n"


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="league.experiment_report")
    ap.add_argument("--standings", required=True)
    ap.add_argument("--tier")
    ap.add_argument("--spsa")
    a = ap.parse_args(argv)
    st = json.load(open(a.standings))
    print(report(st, json.load(open(a.tier)) if a.tier else None, json.load(open(a.spsa)) if a.spsa else None), end="")


if __name__ == "__main__":
    main()
