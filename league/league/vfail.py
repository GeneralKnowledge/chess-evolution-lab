"""V1 divergences, V2 consistency, V3 cross-play + distribution (league/ideas/VFAIL.md). Evaluation only.

python -m league.vfail --runs-root RUNS --chesslab CEL --sf18 SF18 --lab-sf PATCHED --d1 NET --v NET --out DIR
"""

from __future__ import annotations

import glob
import json
import math
import os
import random
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor

import chess
import chess.engine
import chess.pgn

from .uncertainty import _cp, _eng, _par, child
from .uncertainty import wilson
from .uncertainty2 import mcnemar

SEED = 850004
PLY_LO, PLY_HI = 10, 80


# ------------------------------------------------------------------ static net evaluation
_NETS = {}


def _load(chesslab, path):
    if path not in _NETS:
        sys.path.insert(0, chesslab)
        from nnuec import sf18
        from e1b.smallnet import SmallNet
        _NETS[path] = (SmallNet(sf18.load(path).t), sf18)
    return _NETS[path]


def _a(b: chess.Board) -> float:
    mat = sum(len(b.pieces(t, c)) * v for t, v in ((1, 1), (2, 3), (3, 3), (4, 5), (5, 9)) for c in (0, 1))
    m = min(max(mat, 17), 78) / 58.0
    return ((-72.32565836 * m + 185.93832038) * m - 144.58862193) * m + 416.44950446


def static_cp(chesslab, path, boards: list[chess.Board]) -> list[float]:
    """Raw small-net output -> SF18 internal (material scaling) -> cp, from the side to move."""
    import torch
    net, sf18 = _load(chesslab, path)
    n = len(boards)
    if n == 0:
        return []
    W = torch.full((n, 32), -1, dtype=torch.long)
    B = W.clone()
    stm = torch.zeros(n, dtype=torch.long)
    bk = torch.zeros(n, dtype=torch.long)
    for i, b in enumerate(boards):
        w, bl = sf18.halfka_indices(b)
        W[i, :len(w)] = torch.tensor(w)
        B[i, :len(bl)] = torch.tensor(bl)
        stm[i] = 1 if b.turn else 0
        bk[i] = (len(b.piece_map()) - 1) // 4
    with torch.no_grad():
        p, q = net.forward_int(W, B, stm, bk)
    raw = ((125 * p + 131 * q) / 128).tolist()
    out = []
    for r, b in zip(raw, boards):
        npm = sum(len(b.pieces(t, c)) * v for t, v in ((2, 781), (3, 825), (4, 1276), (5, 2538)) for c in (0, 1))
        mat = 534 * (len(b.pieces(1, 0)) + len(b.pieces(1, 1))) + npm
        out.append(r * (77871 + mat) / 77871 * 100 / _a(b))
    return out


def wp(cp: float) -> float:
    return 1 / (1 + math.exp(-max(-2000, min(2000, cp)) / 120))


def quiet(b: chess.Board, mv: chess.Move) -> bool:
    return not (b.is_capture(mv) or b.gives_check(mv) or mv.promotion)


# ------------------------------------------------------------------ games
def load_games(root: str, pattern: str) -> list[dict]:
    out = []
    for d in sorted(glob.glob(os.path.join(root, "*", "*", pattern, "*-85000[12]"))):
        cond = d.split(os.sep)[-4]
        with open(os.path.join(d, "games.pgn")) as f:
            while (g := chess.pgn.read_game(f)) is not None:
                b = g.board()
                plies = []
                for mv in g.mainline_moves():
                    plies.append((b.fen(), mv.uci(), g.headers["White"] if b.turn else g.headers["Black"]))
                    b.push(mv)
                res = g.headers.get("Result", "*")
                out.append({"run": d, "cond": cond, "white": g.headers["White"], "black": g.headers["Black"],
                            "result": res, "plies": plies})
    return out


def _who(name: str) -> str:
    return name.split("@")[0]


def _score_for(game: dict, eng: str) -> float | None:
    r = game["result"]
    if r == "1/2-1/2":
        return 0.5
    if r not in ("1-0", "0-1"):
        return None
    white_won = r == "1-0"
    is_white = _who(game["white"]) == eng
    return 1.0 if white_won == is_white else 0.0


# ------------------------------------------------------------------ workers
def _choices(args):
    lab, d1, v, chunk = args
    e1 = _eng("d1", lab, {"CHESSLAB_NET": "small"}, {"Threads": 1, "Hash": 16, "EvalFileSmall": d1})
    ev = _eng("v", lab, {"CHESSLAB_NET": "small"}, {"Threads": 1, "Hash": 16, "EvalFileSmall": v})
    lim = chess.engine.Limit(nodes=2048)
    out = []
    for fen in chunk:
        b = chess.Board(fen)
        out.append((e1.play(b, lim, game=object()).move.uci(), ev.play(b, lim, game=object()).move.uci()))
    return out


def _judge_children(args):
    sf, chunk = args
    e = _eng("judge", sf, {}, {"Threads": 1, "Hash": 16})
    return [child(e, fen, mv, 20_000) for fen, mv in chunk]


def _judge_pos(args):
    sf, chunk = args
    e = _eng("judgep", sf, {}, {"Threads": 1, "Hash": 16})
    out = []
    for fen in chunk:
        b = chess.Board(fen)
        info = e.analyse(b, chess.engine.Limit(nodes=20_000), game=object())
        pv = info.get("pv") or []
        q = bool(pv) and quiet(b, pv[0])
        out.append((_cp(info["score"], b.turn), q))
    return out


def _child_search(args):
    lab, net, key, chunk = args
    e = _eng(key, lab, {"CHESSLAB_NET": "small"}, {"Threads": 1, "Hash": 16, "EvalFileSmall": net})
    return [child(e, fen, mv, 2048) for fen, mv in chunk]


def _depths(args):
    lab, net, key, chunk = args
    e = _eng(key, lab, {"CHESSLAB_NET": "small"}, {"Threads": 1, "Hash": 16, "EvalFileSmall": net})
    out = []
    for fen in chunk:
        b = chess.Board(fen)
        row = []
        for d in range(1, 13):
            info = e.analyse(b, chess.engine.Limit(depth=d), game=object())
            pv = info.get("pv") or [None]
            row.append((_cp(info["score"], b.turn), pv[0].uci() if pv[0] else None))
        out.append(row)
    return out


def _spearman(x, y):
    def rank(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = rank(x), rank(y)
    mx, my = st.mean(rx), st.mean(ry)
    sx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    sy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / (sx * sy) if sx and sy else 0.0


def _sign(a: list[float], b: list[float]) -> dict:
    """paired: how often a < b vs a > b (lower = better), exact two-sided p."""
    lo = sum(x < y for x, y in zip(a, b))
    hi = sum(x > y for x, y in zip(a, b))
    return {"first_lower": lo, "second_lower": hi, "p": round(mcnemar(lo, hi), 4)}


def _mean_ci(v):
    if len(v) < 2:
        return [None, None, None]
    m, s = st.mean(v), st.stdev(v) / math.sqrt(len(v))
    return [round(m, 2), round(m - 1.96 * s, 2), round(m + 1.96 * s, 2)]


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="league.vfail")
    for k in ("runs_root", "chesslab", "sf18", "lab_sf", "d1", "v", "out"):
        ap.add_argument("--" + k.replace("_", "-"), required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--div-sample", type=int, default=3000)
    ap.add_argument("--cons-n", type=int, default=150, help="V2 positions per side to move")
    ap.add_argument("--dist-n", type=int, default=300, help="V3 positions per set")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    rng = random.Random(SEED)
    W = a.workers
    n = W * 4
    res = {}
    vd = load_games(a.runs_root, "exp-v__vs__exp-d0")
    vs = load_games(a.runs_root, "exp-v__vs__sf18")
    ds = load_games(a.runs_root, "exp-d0__vs__sf18")
    res["games"] = {"v_vs_d0": len(vd), "v_vs_sf18": len(vs), "d0_vs_sf18": len(ds)}
    ex = ProcessPoolExecutor(W)
    try:
        # ---------------- V1 divergences + V3 cross-play
        vpos = [(gi, k, p) for gi, g in enumerate(vd) for k, p in enumerate(g["plies"])
                if _who(p[2]) == "exp-v" and PLY_LO <= k <= PLY_HI and not chess.Board(p[0]).is_check()]
        rng.shuffle(vpos)
        vpos = vpos[:a.div_sample]
        ch = _par(ex, _choices, [p[2][0] for p in vpos], lambda c: (a.lab_sf, a.d1, a.v, c), n)
        div = []
        for (gi, k, p), (m1, mv) in zip(vpos, ch):
            if m1 != mv:
                div.append({"game": gi, "ply": k, "fen": p[0], "d1": m1, "v": mv, "played": p[1],
                            "cond": vd[gi]["cond"], "v_score": _score_for(vd[gi], "exp-v"),
                            "pieces": len(chess.Board(p[0]).piece_map())})
        items = [(d["fen"], d[k]) for d in div for k in ("d1", "v")]
        js = dict(zip(items, _par(ex, _judge_children, items, lambda c: (a.sf18, c), n)))
        cs = {}
        for key, net in (("sd1", a.d1), ("sv", a.v)):
            cs[key] = dict(zip(items, _par(ex, _child_search, items, lambda c, key=key, net=net: (a.lab_sf, net, key, c), n)))
        kids = {}
        for fen, mv in items:
            b = chess.Board(fen)
            b.push_uci(mv)
            kids[(fen, mv)] = b
        st1 = dict(zip(items, [-x for x in static_cp(a.chesslab, a.d1, [kids[i] for i in items])]))
        stv = dict(zip(items, [-x for x in static_cp(a.chesslab, a.v, [kids[i] for i in items])]))
        for d in div:
            f = d["fen"]
            d["judge_cost"] = js[(f, d["d1"])] - js[(f, d["v"])]          # > 0: V's move worse
            d["v_static_pref"] = stv[(f, d["v"])] - stv[(f, d["d1"])]      # > 0: V's net prefers V's move
            d["d1_static_pref"] = st1[(f, d["v"])] - st1[(f, d["d1"])]     # > 0: D1's net prefers V's move
            d["v_search_pref"] = cs["sv"][(f, d["v"])] - cs["sv"][(f, d["d1"])]
            d["d1_search_pref"] = cs["sd1"][(f, d["v"])] - cs["sd1"][(f, d["d1"])]
        res["divergence"] = summarise_div(vpos, div)
        # ---------------- V2 consistency
        pool_v = [p for g in vd for k, p in enumerate(g["plies"]) if _who(p[2]) == "exp-v" and PLY_LO <= k <= PLY_HI
                  and not chess.Board(p[0]).is_check()]
        pool_d = [p for g in vd for k, p in enumerate(g["plies"]) if _who(p[2]) == "exp-d0" and PLY_LO <= k <= PLY_HI
                  and not chess.Board(p[0]).is_check()]
        rng.shuffle(pool_v)
        rng.shuffle(pool_d)
        cons = pool_v[:a.cons_n] + pool_d[:a.cons_n]
        # transition
        tr = {"d1": [], "v": []}
        for net_key, net in (("d1", a.d1), ("v", a.v)):
            par, chi = [], []
            for fen, mv, _ in cons:
                b = chess.Board(fen)
                m = chess.Move.from_uci(mv)
                if quiet(b, m):
                    c = b.copy()
                    c.push(m)
                    if not c.is_check():
                        par.append(b)
                        chi.append(c)
            sp, sc = static_cp(a.chesslab, net, par), static_cp(a.chesslab, net, chi)
            tr[net_key] = [abs(x + y) for x, y in zip(sp, sc)]
        # sibling
        sib_items, sib_par = [], []
        for fen, _, _ in cons:
            b = chess.Board(fen)
            qs = [m for m in b.legal_moves if quiet(b, m)]
            if len(qs) >= 4:
                sib_par.append(fen)
                sib_items += [(fen, m.uci()) for m in qs]
        sj = dict(zip(sib_items, _par(ex, _judge_children, sib_items, lambda c: (a.sf18, c), n)))
        sib_boards = []
        for fen, mv in sib_items:
            b = chess.Board(fen)
            b.push_uci(mv)
            sib_boards.append(b)
        sstat = {k: dict(zip(sib_items, [-x for x in static_cp(a.chesslab, net, sib_boards)]))
                 for k, net in (("d1", a.d1), ("v", a.v))}
        sib = {"d1": {"rho": [], "spread": [], "top1": []}, "v": {"rho": [], "spread": [], "top1": []}}
        for fen in sib_par:
            its = [i for i in sib_items if i[0] == fen]
            jv = [sj[i] for i in its]
            for k in ("d1", "v"):
                nv = [sstat[k][i] for i in its]
                res_ = [x - y for x, y in zip(nv, jv)]
                mu = st.mean(res_)
                sib[k]["rho"].append(_spearman(nv, jv))
                sib[k]["spread"].append(math.sqrt(st.mean([(r - mu) ** 2 for r in res_])))
                sib[k]["top1"].append(max(range(len(its)), key=lambda i: nv[i]) == max(range(len(its)), key=lambda i: jv[i]))
        # depth stability
        dep = {}
        fens = [p[0] for p in cons]
        for k, net in (("d1", a.d1), ("v", a.v)):
            dep[k] = _par(ex, _depths, fens, lambda c, k=k, net=net: (a.lab_sf, net, "dep" + k, c), n)
        stat0 = {k: static_cp(a.chesslab, net, [chess.Board(f) for f in fens]) for k, net in (("d1", a.d1), ("v", a.v))}
        dstab = {}
        for k in ("d1", "v"):
            jumps = [st.mean([abs(r[i + 1][0] - r[i][0]) for i in range(11)]) for r in dep[k]]
            changes = [sum(r[i + 1][1] != r[i][1] for i in range(11)) for r in dep[k]]
            flips = [sum((r[i + 1][0] > 0) != (r[i][0] > 0) for i in range(11) if r[i][0] and r[i + 1][0]) for r in dep[k]]
            gap = [abs(s0 - r[-1][0]) for s0, r in zip(stat0[k], dep[k])]
            dstab[k] = {"jump": jumps, "move_changes": changes, "sign_flips": flips, "static_vs_d12": gap}
        res["consistency"] = {
            "positions": len(cons),
            "transition": {k: {"n": len(v), "median": round(st.median(v), 1),
                               "p90": round(sorted(v)[int(0.9 * len(v))], 1)} for k, v in tr.items()},
            "transition_paired": _sign(tr["v"], tr["d1"]) if len(tr["v"]) == len(tr["d1"]) else None,
            "sibling": {k: {"parents": len(v["rho"]), "rho_mean": round(st.mean(v["rho"]), 3),
                            "spread_mean": round(st.mean(v["spread"]), 1), "top1": round(st.mean(v["top1"]), 3)}
                        for k, v in sib.items()},
            "sibling_paired": {"spread": _sign(sib["v"]["spread"], sib["d1"]["spread"]),
                               "rho_lower_is_worse": _sign([-x for x in sib["v"]["rho"]], [-x for x in sib["d1"]["rho"]])},
            "depth": {k: {m: round(st.mean(v), 2) for m, v in d.items()} for k, d in dstab.items()},
            "depth_paired": {m: _sign(dstab["v"][m], dstab["d1"][m]) for m in ("jump", "move_changes", "sign_flips", "static_vs_d12")},
        }
        # ---------------- V3 distribution
        pv = [p[0] for g in vs for k, p in enumerate(g["plies"]) if _who(p[2]) == "exp-v" and PLY_LO <= k <= PLY_HI
              and not chess.Board(p[0]).is_check()]
        pd = [p[0] for g in ds for k, p in enumerate(g["plies"]) if _who(p[2]) == "exp-d0" and PLY_LO <= k <= PLY_HI
              and not chess.Board(p[0]).is_check()]
        rng.shuffle(pv)
        rng.shuffle(pd)
        dist = {}
        for name, fens_ in (("v_steered", pv[:a.dist_n]), ("d0_steered", pd[:a.dist_n])):
            jp = _par(ex, _judge_pos, fens_, lambda c: (a.sf18, c), n)
            keep = [(f, j) for f, (j, q) in zip(fens_, jp) if q]
            bs = [chess.Board(f) for f, _ in keep]
            e = {}
            for k, net in (("d1", a.d1), ("v", a.v)):
                s = static_cp(a.chesslab, net, bs)
                e[k] = [abs(wp(x) - wp(j)) for x, (_, j) in zip(s, keep)]
            gap = [x - y for x, y in zip(e["v"], e["d1"])]
            dist[name] = {"n": len(keep), "d1_err": round(st.mean(e["d1"]), 4), "v_err": round(st.mean(e["v"]), 4),
                          "v_minus_d1": _mean_ci(gap)}
        res["distribution"] = dist
    finally:
        procs = list(getattr(ex, "_processes", {}).values())
        ex.shutdown(wait=False, cancel_futures=True)
        for pr in procs:
            pr.terminate()
    with open(os.path.join(a.out, "divergences.jsonl"), "w") as f:
        for d in div:
            f.write(json.dumps(d) + "\n")
    json.dump(res, open(os.path.join(a.out, "vfail-summary.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


def summarise_div(vpos, div) -> dict:
    out = {"v_moves_sampled": len(vpos), "divergent": len(div),
           "divergence_rate": round(len(div) / max(1, len(vpos)), 3)}
    costs = [d["judge_cost"] for d in div]
    out["judge_cost_mean"] = _mean_ci(costs)
    out["v_move_worse_ge50"] = round(sum(c >= 50 for c in costs) / max(1, len(costs)), 3)
    out["v_move_better_ge50"] = round(sum(c <= -50 for c in costs) / max(1, len(costs)), 3)
    bad = [d for d in div if d["judge_cost"] >= 50]
    out["bad_divergences"] = len(bad)
    if bad:
        out["bad_v_net_prefers_own"] = round(sum(d["v_static_pref"] > 0 for d in bad) / len(bad), 3)
        out["bad_d1_net_also_prefers_v"] = round(sum(d["d1_static_pref"] > 0 for d in bad) / len(bad), 3)
        out["bad_v_search_prefers_own"] = round(sum(d["v_search_pref"] > 0 for d in bad) / len(bad), 3)
        out["bad_d1_search_also_prefers_v"] = round(sum(d["d1_search_pref"] > 0 for d in bad) / len(bad), 3)
    for name, f in (("opening(>=26 pieces)", lambda d: d["pieces"] >= 26), ("middlegame", lambda d: 12 <= d["pieces"] < 26),
                    ("endgame(<12)", lambda d: d["pieces"] < 12)):
        sub = [d["judge_cost"] for d in div if f(d)]
        out[f"cost_{name}"] = {"n": len(sub), "mean_ci": _mean_ci(sub)}
    for name, val in (("v_lost", 0.0), ("v_drew", 0.5), ("v_won", 1.0)):
        sub = [d["judge_cost"] for d in div if d["v_score"] == val]
        out[f"cost_when_{name}"] = {"n": len(sub), "mean_ci": _mean_ci(sub)}
    for cond in ("equal_nodes", "equal_time"):
        sub = [d["judge_cost"] for d in div if d["cond"] == cond]
        out[f"cost_{cond}"] = {"n": len(sub), "mean_ci": _mean_ci(sub)}
    return out


if __name__ == "__main__":
    main()
