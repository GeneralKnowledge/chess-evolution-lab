"""O1 first experiment: identify a hidden opponent configuration from its moves, and
predict its next move better than a position-only baseline.

Split by whole game per opponent: first half of games fit the move models, the next
sixth calibrate the posterior temperature and the out-of-library threshold, the rest
are the test set. Held-out opponents (configs.HELD_OUT) appear only in the test set.

Usage: python -m opponent.experiment --run runs/o1 [--out runs/o1/results]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
from collections import Counter, defaultdict

import numpy as np

from .configs import HELD_OUT, LIBRARY
from .model import MoveModel, feature_names, featurise, posterior, time_loglik

PREFIXES = [1, 3, 5, 10, 20, 40, 10_000]


def load(run: str, sim_keys: tuple[str, ...] = ("sims",)) -> dict[str, list[dict]]:
    """game_id -> list of observation dicts with X, y (only informative positions)."""
    games: dict[str, list[dict]] = defaultdict(list)
    state = {}
    if "sims_state" in sim_keys:
        for line in open(os.path.join(run, "sims_state.jsonl")):
            r = json.loads(line)
            state[(r["game_id"], r["ply"])] = r["sims_state"]
    for line in open(os.path.join(run, "features.jsonl")):
        rec = json.loads(line)
        if "sims_state" in sim_keys:
            rec["sims_state"] = state[(rec["game_id"], rec["ply"])]
        f = featurise(rec, sim_keys)
        if f is None:
            continue
        X, y, legal = f
        games[rec["game_id"]].append({"X": X, "y": y, "legal": legal, "time_ms": rec["time_ms"],
                                      "ply": rec["ply"], "opponent": rec["opponent"],
                                      "ref128": max(rec["ref"]["128000"], key=rec["ref"]["128000"].get)})
    for g in games.values():
        g.sort(key=lambda o: o["ply"])
    return games


def game_index(gid: str) -> int:
    return int(re.search(r"-g(\d+)$", gid).group(1))


def split(games: dict, names: list[str]) -> dict[str, dict[str, list[str]]]:
    out = {}
    for n in names:
        gids = sorted((g for g in games if games[g][0]["opponent"] == n), key=game_index)
        G = len(gids)
        nf, nc = G // 2, max(1, G // 6)
        out[n] = {"fit": gids[:nf], "cal": gids[nf:nf + nc], "test": gids[nf + nc:]}
    return out


def game_loglik(models: dict[str, MoveModel], obs: list[dict]) -> np.ndarray:
    """[n_moves x n_opp] per-move log-likelihoods."""
    names = list(models)
    return np.array([[models[n].logp(o["X"], o["y"]) for n in names] for o in obs])


def calibrate_tau(models, games, gids, names) -> float:
    best, best_tau = None, 1.0
    lls = [(game_loglik(models, games[g]), names.index(games[g][0]["opponent"])) for g in gids]
    for tau in [1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32]:
        loss, n = 0.0, 0
        for L, t in lls:
            for k in PREFIXES:
                if k > len(L) and k != PREFIXES[-1]:
                    continue
                p = posterior(L[:k].sum(0), tau)
                loss -= math.log(max(p[t], 1e-12))
                n += 1
        if best is None or loss / n < best:
            best, best_tau = loss / n, tau
    return float(best_tau)


def predict_metrics(dists: list[np.ndarray], ys: list[int]) -> dict:
    top1 = np.mean([int(np.argmax(p) == y) for p, y in zip(dists, ys)])
    top3 = np.mean([int(y in np.argsort(-p)[:3]) for p, y in zip(dists, ys)])
    nll = np.mean([-math.log(max(p[y], 1e-12)) for p, y in zip(dists, ys)])
    return {"top1": round(float(top1), 4), "top3": round(float(top3), 4), "nll": round(float(nll), 4), "n": len(ys)}


def bootstrap_diff(per_game_a: list[list[float]], per_game_b: list[list[float]], iters=2000, seed=1):
    """Paired bootstrap over games of mean(a) - mean(b) (per-position values)."""
    rng = random.Random(seed)
    idx = list(range(len(per_game_a)))
    diffs = []
    for _ in range(iters):
        s = [rng.choice(idx) for _ in idx]
        a = [v for i in s for v in per_game_a[i]]
        b = [v for i in s for v in per_game_b[i]]
        diffs.append(np.mean(a) - np.mean(b))
    a = [v for g in per_game_a for v in g]
    b = [v for g in per_game_b for v in g]
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {"diff": round(float(np.mean(a) - np.mean(b)), 4), "ci95": [round(float(lo), 4), round(float(hi), 4)]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out")
    ap.add_argument("--l2", type=float, default=1.0)
    ap.add_argument("--sims", choices=["fresh", "stateful", "both", "none"], default="fresh",
                    help="simulator features: fresh-hash, game-replay, both, or none")
    ap.add_argument("--library", choices=["configs", "auto"], default="configs",
                    help="configs: library/held-out from configs.py; auto: every opponent in the run")
    a = ap.parse_args()
    sim_keys = {"fresh": ("sims",), "stateful": ("sims_state",), "both": ("sims", "sims_state"), "none": ()}[a.sims]
    FEATURES = feature_names(sim_keys)
    D = len(FEATURES)
    out = a.out or os.path.join(a.run, f"results-{a.sims}")
    os.makedirs(out, exist_ok=True)
    games = load(a.run, sim_keys)
    present = {o[0]["opponent"] for o in games.values()}
    if a.library == "auto":  # every opponent in the run (e.g. league records)
        names, held = sorted(present), []
    else:
        names = [o.name for o in LIBRARY if o.name in present]
        held = [o.name for o in HELD_OUT if o.name in present]
    sp = split(games, names)
    res: dict = {"sims": a.sims, "library": names, "held_out": held, "features": FEATURES,
                 "split_games": {n: {k: len(v) for k, v in sp[n].items()} for n in names}}

    # --- fit -------------------------------------------------------------------------
    models = {n: MoveModel(a.l2, D).fit([(o["X"], o["y"]) for g in sp[n]["fit"] for o in games[g]]) for n in names}
    pooled = MoveModel(a.l2, D).fit([(o["X"], o["y"]) for n in names for g in sp[n]["fit"] for o in games[g]])
    res["weights"] = {n: dict(zip(FEATURES, np.round(m.w, 3).tolist())) for n, m in models.items()}
    res["weights"]["pooled (position-only)"] = dict(zip(FEATURES, np.round(pooled.w, 3).tolist()))
    cal = [g for n in names for g in sp[n]["cal"]]
    tau = calibrate_tau(models, games, cal, names)
    res["tau"] = tau

    # time side signal (log time per move, Gaussian per opponent)
    tstats = {}
    for n in names:
        x = np.log(np.maximum([o["time_ms"] for g in sp[n]["fit"] for o in games[g]], 0.05))
        tstats[n] = (float(x.mean()), float(max(x.std(), 0.05)))

    # Out-of-library test (goodness of fit): for each opponent c, the mean and sd of its
    # model's per-move log-likelihood on its own calibration games. A game whose top model
    # c* fits it much worse OR much better than c* fits its own games (|z| > 3) is flagged
    # "unknown": two-sided, because a strong unknown engine can look "too good" for a weak model.
    gof = {}
    for i, n in enumerate(names):
        v = np.concatenate([game_loglik(models, games[g])[:, i] for g in sp[n]["cal"]])
        gof[n] = (float(v.mean()), float(max(v.std(), 1e-3)))
    res["gof_per_move"] = {n: [round(m, 3), round(sd, 3)] for n, (m, sd) in gof.items()}

    def gof_z(L: np.ndarray) -> float:
        i = int(np.argmax(L.sum(0)))
        mu, sd = gof[names[i]]
        return float((L[:, i].sum() - len(L) * mu) / (sd * math.sqrt(len(L))))

    def flagged(L: np.ndarray) -> bool:
        return abs(gof_z(L)) > 3

    # --- identification on test games -------------------------------------------------
    test = [g for n in names for g in sp[n]["test"]]
    ident = {k: {"correct": 0, "p_true": [], "n": 0} for k in PREFIXES}
    ident_time = {k: {"correct": 0, "n": 0} for k in PREFIXES}
    confusion = defaultdict(lambda: defaultdict(int))
    per_game = []
    for g in test:
        obs = games[g]
        t = names.index(obs[0]["opponent"])
        L = game_loglik(models, obs)
        for k in PREFIXES:
            if k > len(L) and k != PREFIXES[-1]:
                continue
            p = posterior(L[:k].sum(0), tau)
            ident[k]["correct"] += int(np.argmax(p) == t)
            ident[k]["p_true"].append(float(p[t]))
            ident[k]["n"] += 1
            tl = np.array([time_loglik([o["time_ms"] for o in obs[:k]], *tstats[n]) for n in names])
            pt = posterior(L[:k].sum(0) + tl * tau, tau)
            ident_time[k]["correct"] += int(np.argmax(pt) == t)
            ident_time[k]["n"] += 1
        p = posterior(L.sum(0), tau)
        confusion[names[t]][names[int(np.argmax(p))]] += 1
        per_game.append({"game": g, "true": names[t], "moves": len(L), "top": names[int(np.argmax(p))],
                         "p_top": round(float(p.max()), 3), "p_true": round(float(p[t]), 3),
                         "gof_z": round(gof_z(L), 2), "flag_unknown": flagged(L)})
    res["identification"] = {
        ("all" if k == PREFIXES[-1] else str(k)): {
            "accuracy": round(v["correct"] / max(v["n"], 1), 3),
            "mean_p_true": round(float(np.mean(v["p_true"])) if v["p_true"] else 0, 3), "games": v["n"]}
        for k, v in ident.items()}
    res["identification_with_time"] = {
        ("all" if k == PREFIXES[-1] else str(k)): round(v["correct"] / max(v["n"], 1), 3)
        for k, v in ident_time.items()}
    res["confusion_full_game"] = {k: dict(v) for k, v in confusion.items()}
    res["test_games"] = per_game
    res["flagged_unknown_library_test"] = round(float(np.mean([x["flag_unknown"] for x in per_game])), 3)

    # two games of the same opponent pooled
    two = {"correct": 0, "n": 0}
    for n in names:
        gl = sp[n]["test"]
        for i in range(0, len(gl) - 1, 2):
            L = np.vstack([game_loglik(models, games[gl[i]]), game_loglik(models, games[gl[i + 1]])])
            two["correct"] += int(np.argmax(posterior(L.sum(0), tau)) == names.index(n))
            two["n"] += 1
    res["identification_two_games"] = {"accuracy": round(two["correct"] / max(two["n"], 1), 3), "pairs": two["n"]}

    # --- prediction --------------------------------------------------------------------
    def predict_sets(gids):
        sets = {"ref128_top": ([], []), "pooled": ([], []), "online_fingerprint": ([], []), "oracle_identity": ([], [])}
        per_game_nll = {k: [] for k in sets}
        per_game_top1 = {k: [] for k in sets}
        for g in gids:
            obs = games[g]
            true = obs[0]["opponent"]
            loglik = np.zeros(len(names))
            gnll = {k: [] for k in sets}
            gtop = {k: [] for k in sets}
            for o in obs:
                X, y = o["X"], o["y"]
                P = np.array([models[n].proba(X) for n in names])
                post = posterior(loglik, tau)
                ref = np.full(len(o["legal"]), 1e-3)
                ref[o["legal"].index(o["ref128"])] = 1.0
                d = {"ref128_top": ref / ref.sum(), "pooled": pooled.proba(X),
                     "online_fingerprint": post @ P,
                     "oracle_identity": P[names.index(true)] if true in names else post @ P}
                for k, p in d.items():
                    sets[k][0].append(p)
                    sets[k][1].append(y)
                    gnll[k].append(-math.log(max(p[y], 1e-12)))
                    gtop[k].append(float(np.argmax(p) == y))
                loglik += np.log(np.maximum(P[:, y], 1e-12))
            for k in sets:
                per_game_nll[k].append(gnll[k])
                per_game_top1[k].append(gtop[k])
        m = {k: predict_metrics(*v) for k, v in sets.items()}
        m["online_minus_pooled_top1"] = bootstrap_diff(per_game_top1["online_fingerprint"], per_game_top1["pooled"])
        m["pooled_minus_online_nll"] = bootstrap_diff(per_game_nll["pooled"], per_game_nll["online_fingerprint"])
        return m

    res["prediction_library"] = predict_sets(test)
    res["prediction_by_opponent"] = {n: {k: v for k, v in predict_sets(sp[n]["test"]).items()
                                         if not k.endswith(("_top1", "_nll"))} for n in names}

    # --- held-out opponents --------------------------------------------------------------
    res["held_out"] = {}
    for h in held:
        gids = sorted((g for g in games if games[g][0]["opponent"] == h), key=game_index)
        posts, flags = [], []
        for g in gids:
            L = game_loglik(models, games[g])
            posts.append(posterior(L.sum(0), tau))
            flags.append(flagged(L))
        mean_post = np.mean(posts, 0)
        res["held_out"][h] = {
            "games": len(gids),
            "mean_posterior": {n: round(float(p), 3) for n, p in zip(names, mean_post)},
            "top_counts": {n: int(sum(int(np.argmax(p) == i) for p in posts)) for i, n in enumerate(names)},
            "flagged_unknown": round(float(np.mean(flags)), 3),
            "prediction": {k: v for k, v in predict_sets(gids).items() if k != "oracle_identity"},
        }

    # --- grouped identification (engine family, search type) ----------------------------
    groups = {}
    gpath = os.path.join(a.run, "games.jsonl")
    for line in open(gpath):
        g = json.loads(line)
        if g["opponent"] in names and g["opponent"] not in groups:
            groups[g["opponent"]] = {"family": g.get("family"), "search": g.get("search")}
    for n in names:
        if not groups.get(n, {}).get("family"):
            try:
                o = next(o for o in LIBRARY if o.name == n)
                groups[n] = {"family": f"{o.family}/{o.style}", "search": "ab"}
            except StopIteration:
                groups[n] = {"family": n, "search": "?"}
    res["groups"] = groups
    grouped = {}
    for key in ("family", "search"):
        labels = sorted({groups[n][key] for n in names})
        correct, n_games = 0, 0
        for g in test:
            L = game_loglik(models, games[g])
            p = posterior(L.sum(0), tau)
            mass = {lab: sum(p[i] for i, n in enumerate(names) if groups[n][key] == lab) for lab in labels}
            correct += int(max(mass, key=mass.get) == groups[games[g][0]["opponent"]][key])
            n_games += 1
        grouped[key] = {"labels": labels, "accuracy_full_game": round(correct / max(n_games, 1), 3)}
    res["identification_grouped"] = grouped
    print("grouped", json.dumps(grouped))

    # --- background ("unknown engine") hypothesis ----------------------------------------
    # The pooled model joins the library as an extra hypothesis, "unknown": the posterior
    # can then put its mass on "some engine like these, but none of them" (a universal
    # background model, as in speaker verification).
    ext = dict(models)
    ext["unknown"] = pooled
    enames = list(ext)

    def ext_top(g):
        L = game_loglik(ext, games[g])
        p = posterior(L.sum(0), tau)
        return enames[int(np.argmax(p))], float(p[enames.index("unknown")])

    lib_tops = [(games[g][0]["opponent"], *ext_top(g)) for g in test]
    bg = {"library_test_correct": round(float(np.mean([t == top for t, top, _ in lib_tops])), 3),
          "library_test_called_unknown": round(float(np.mean([top == "unknown" for _, top, _ in lib_tops])), 3)}
    for h in held:
        gids = [g for g in games if games[g][0]["opponent"] == h]
        tops = [ext_top(g) for g in gids]
        bg[h] = {"called_unknown": round(float(np.mean([t == "unknown" for t, _ in tops])), 3),
                 "mean_p_unknown": round(float(np.mean([pu for _, pu in tops])), 3),
                 "top_counts": dict(Counter(t for t, _ in tops))}
    res["background_model"] = bg
    print("background", json.dumps(bg))

    json.dump(res, open(os.path.join(out, "results.json"), "w"), indent=1)
    print(json.dumps({k: res[k] for k in ["tau", "identification", "identification_two_games",
                                          "identification_with_time", "prediction_library",
                                          "flagged_unknown_library_test"]}, indent=1))
    for h, v in res["held_out"].items():
        print(h, json.dumps(v, indent=1))


if __name__ == "__main__":
    main()
