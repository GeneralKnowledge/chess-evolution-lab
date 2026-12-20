"""Uncertainty diagnostic U2 (league/ideas/UNCERTAINTY.md, U2 section): unanchored positions.

python -m league.uncertainty2 --book UHO.epd --sf16 SF16 --sf18 SF18 --sf17 SF17.1 --ethereal ETH \
    --lab-sf PATCHED_SF18 --model K0=net --model D1=net --model V=net --out DIR [--workers 4]
"""

from __future__ import annotations

import json
import math
import os
import random
from concurrent.futures import ProcessPoolExecutor

import chess
import chess.engine

from .uncertainty import _cp, _eng, _par, categorise, child, wilson

SEED = 850003
GAMES, PER_GAME, PLY_LO, PLY_HI = 100, 10, 10, 80


def _games(args):
    sf16, eth, jobs = args
    a = _eng("sf16", sf16, {}, {"Threads": 1, "Hash": 16})
    b = _eng("eth", eth, {}, {"Threads": 1, "Hash": 16})
    out = []
    for gi, fen in jobs:
        board = chess.Board(fen)
        white = a if gi % 2 == 0 else b
        black = b if gi % 2 == 0 else a
        g = object()
        while not board.is_game_over(claim_draw=True) and board.ply() < 400:
            e = white if board.turn else black
            board.push(e.play(board, chess.engine.Limit(nodes=2048), game=g).move)
        out.append({"game": gi, "start": fen, "moves": [m.uci() for m in board.move_stack]})
    return out


def _pairs(args):
    eth, chunk = args
    e = _eng("eth_pair", eth, {}, {"Threads": 1, "Hash": 16})
    out = []
    for fen in chunk:
        info = e.analyse(chess.Board(fen), chess.engine.Limit(nodes=200_000), multipv=2, game=object())
        mv = [i["pv"][0].uci() for i in info if i.get("pv")]
        out.append(mv if len(mv) == 2 else None)
    return out


def _scores(args):
    key, cmd, nodes, chunk = args
    e = _eng(key, cmd, {}, {"Threads": 1, "Hash": 16})
    return [child(e, fen, mv, nodes) for fen, mv in chunk]


def _model(args):
    name, cmd, net, chunk = args
    e = _eng(name, cmd, {"CHESSLAB_NET": "small"}, {"Threads": 1, "Hash": 16, "EvalFileSmall": net})
    out = []
    for p in chunk:
        b = chess.Board(p["fen"])
        lim = chess.engine.Limit(nodes=2048)
        mv = e.play(b, lim, game=object()).move.uci()
        sc = {}
        for k in ("A", "B"):
            info = e.analyse(b, lim, root_moves=[chess.Move.from_uci(p[k])], game=object())
            sc[k] = _cp(info["score"], b.turn)
        out.append({"choice": mv, "d": sc["B"] - sc["A"]})
    return out


def mcnemar(b: int, c: int) -> float:
    """Exact two-sided McNemar p from the discordant counts."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def summarise(ps, models):
    rel = ("clearly_superior", "search_dependent", "moderate", "inferior")
    unrel = ("engine_uncertain", "reversal")
    out = {"n": len(ps), "categories": {}, "bins": {}, "paired": {}}

    def row(sub):
        r = {"n": len(sub)}
        dec = [p for p in sub if abs(p["m"]) >= 30]
        for m in models:
            kb = sum(p["res"][m]["choice"] == p["better"] for p in dec)
            kw = sum(p["res"][m]["choice"] == p["worse"] for p in dec)
            ag = [(p["res"][m]["d"] > 0) == (p["m"] > 0) for p in dec if p["res"][m]["d"] != 0]
            inpair = sum(p["res"][m]["choice"] in (p["A"], p["B"]) for p in sub)
            r[m] = {"decisive_n": len(dec), "better": round(kb / max(1, len(dec)), 3),
                    "better_ci": [round(x, 3) for x in wilson(kb, len(dec))],
                    "worse": round(kw / max(1, len(dec)), 3),
                    "in_pair": round(inpair / max(1, len(sub)), 3),
                    "regret": round(sum(p["res"][m]["regret"] for p in sub) / max(1, len(sub)), 1),
                    "sign": round(sum(ag) / max(1, len(ag)), 3), "sign_n": len(ag)}
        return r
    from .uncertainty import CATS
    for cat in CATS + ("all",):
        out["categories"][cat] = row([p for p in ps if cat == "all" or p["cat"] == cat])
    for lo, hi, key in ((30, 100, "30..100"), (100, 1e9, "100..")):
        for grp, cats in (("reliable", rel), ("unreliable", unrel)):
            out["bins"][f"{key} {grp}"] = row([p for p in ps if lo <= abs(p["m"]) < hi and p["cat"] in cats])
    dec = [p for p in ps if abs(p["m"]) >= 30]
    for i, x in enumerate(models):
        for y in models[i + 1:]:
            b = sum(p["res"][x]["choice"] == p["better"] and p["res"][y]["choice"] != p["better"] for p in dec)
            c = sum(p["res"][y]["choice"] == p["better"] and p["res"][x]["choice"] != p["better"] for p in dec)
            rx = sum(p["res"][x]["regret"] < p["res"][y]["regret"] for p in ps)
            ry = sum(p["res"][y]["regret"] < p["res"][x]["regret"] for p in ps)
            out["paired"][f"{x} vs {y}"] = {"better_only_first": b, "better_only_second": c, "mcnemar_p": round(mcnemar(b, c), 4),
                                            "lower_regret_first": rx, "lower_regret_second": ry,
                                            "sign_test_p": round(mcnemar(rx, ry), 4)}
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="league.uncertainty2")
    for k in ("book", "sf16", "sf18", "sf17", "ethereal", "lab_sf", "out"):
        ap.add_argument("--" + k.replace("_", "-"), required=True)
    ap.add_argument("--model", action="append", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--games", type=int, default=GAMES)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    rng = random.Random(SEED)
    lines = open(a.book).read().splitlines()
    openings = [" ".join(l.split()[:4]) + " 0 1" for l in rng.sample(lines, a.games)]
    W = a.workers
    n = W * 4
    models = [m.split("=", 1) for m in a.model]
    ex = ProcessPoolExecutor(W)
    try:
        jobs = list(enumerate(openings))
        games = [g for part in ex.map(_games, [(a.sf16, a.ethereal, jobs[i::W]) for i in range(W)]) for g in part]
        games.sort(key=lambda g: g["game"])
        json.dump(games, open(os.path.join(a.out, "u2-games.json"), "w"))
        seen, ps = set(), []
        for g in games:
            b = chess.Board(g["start"])
            boards = []
            for mv in g["moves"]:
                b.push_uci(mv)
                boards.append(b.copy(stack=False))
            cand = [x for x in boards if PLY_LO <= x.ply() - chess.Board(g["start"]).ply() <= PLY_HI]
            rng.shuffle(cand)
            k = 0
            for x in cand:
                key = " ".join(x.fen().split()[:4])
                if k >= PER_GAME or x.is_check() or x.is_game_over() or x.legal_moves.count() < 2 or key in seen:
                    continue
                seen.add(key)
                ps.append({"game": g["game"], "fen": x.fen()})
                k += 1
        pairs = _par(ex, _pairs, [p["fen"] for p in ps], lambda c: (a.ethereal, c), n)
        ps = [dict(p, A=pr[0], B=pr[1]) for p, pr in zip(ps, pairs) if pr]
        items = [(p["fen"], p[k]) for p in ps for k in ("A", "B")]
        sc = {}
        for key, cmd, nodes in (("deep", a.sf18, 1_000_000), ("sf17", a.sf17, 500_000), ("ethc", a.ethereal, 1_000_000),
                                ("shallow", a.sf18, 20_000)):
            sc[key] = dict(zip(items, _par(ex, _scores, items, lambda c, key=key, cmd=cmd, nodes=nodes: (key, cmd, nodes, c), n)))
        for p in ps:
            g = lambda key, mv: sc[key][(p["fen"], mv)]
            p["deep_A"], p["deep_B"] = g("deep", p["A"]), g("deep", p["B"])
            p["m"] = p["deep_B"] - p["deep_A"]
            p["s"] = g("shallow", p["B"]) - g("shallow", p["A"])
            p["confirm"] = [g("sf17", p["B"]) - g("sf17", p["A"]), g("ethc", p["B"]) - g("ethc", p["A"])]
            p["cat"] = categorise(p["m"], p["s"], p["confirm"])
            p["better"], p["worse"] = (p["B"], p["A"]) if p["m"] > 0 else (p["A"], p["B"])
            p["res"] = {}
        for name, net in models:
            r = _par(ex, _model, ps, lambda c, name=name, net=net: (name, a.lab_sf, net, c), n)
            for p, x in zip(ps, r):
                p["res"][name] = x
        need = sorted({(p["fen"], x["choice"]) for p in ps for x in p["res"].values() if x["choice"] not in (p["A"], p["B"])})
        dv = dict(zip(need, _par(ex, _scores, need, lambda c: ("deep", a.sf18, 1_000_000, c), n)))
        for p in ps:
            for x in p["res"].values():
                c = x["choice"]
                v = p["deep_A"] if c == p["A"] else p["deep_B"] if c == p["B"] else dv[(p["fen"], c)]
                best = max(p["deep_A"], p["deep_B"], v)
                x["deep_choice"], x["regret"] = v, max(-1000, min(1000, best - v))
    finally:
        procs = list(getattr(ex, "_processes", {}).values())
        ex.shutdown(wait=False, cancel_futures=True)
        for pr in procs:
            pr.terminate()
    with open(os.path.join(a.out, "u2-positions.jsonl"), "w") as f:
        for p in ps:
            f.write(json.dumps(p) + "\n")
    summ = summarise(ps, [m[0] for m in models])
    summ["games"] = len(games)
    summ["deep_scored_other_moves"] = len(need)
    json.dump(summ, open(os.path.join(a.out, "u2-summary.json"), "w"), indent=1)
    print(json.dumps({k: summ[k] for k in ("n", "paired")}, indent=1))


if __name__ == "__main__":
    main()
