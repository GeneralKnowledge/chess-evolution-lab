"""Arm V data (ideas/EXPERIMENT.md): train-split `evaluation` labels of the Chess Ideas Library,
as fine-tuning rows in the chess lab's distillation format (e1b/data.py npz), mixed 1:4 with
big-net distillation rows (the teacher D1 was distilled from).

Library rows: for each train-split label with lesson `evaluation`, both child positions (after the
better move and after the move it beat), each walked along the deep PV through checks and captures
to a quiet position, target = the deep engine's score for that move, seen
from the child's side to move, converted to Stockfish internal units with SF18's win-rate model
and with evaluate()'s material scaling undone (as e1b/search_labels.py). In-check children are
skipped (Stockfish never evaluates them statically). Scores are clipped to +-2000 cp.

Distillation rows: an existing e1b/data.py npz built with --teacher big from games that are not
in the library (the fresh run, seeds 830002-830003).

The library rows are repeated so that they make up `share` of the rows (default 0.2 = 1:4).
Every library record gets its own game id, so e1b/train.py's whole-game validation split keeps
both children of one record together.
"""

from __future__ import annotations

import json
import os
import sys

import chess


def to_internal(cp: float, b: chess.Board) -> float:
    mat = sum(len(b.pieces(t, c)) * v for t, v in ((1, 1), (2, 3), (3, 3), (4, 5), (5, 9)) for c in (0, 1))
    m = min(max(mat, 17), 78) / 58.0
    a = ((-72.32565836 * m + 185.93832038) * m - 144.58862193) * m + 416.44950446
    return cp * a / 100.0


def raw_target(cp: float, b: chess.Board) -> int:
    iv = to_internal(max(-2000, min(2000, cp)), b)
    npm = sum(len(b.pieces(t, c)) * v for t, v in ((2, 781), (3, 825), (4, 1276), (5, 2538)) for c in (0, 1))
    mat = 534 * (len(b.pieces(1, 0)) + len(b.pieces(1, 1))) + npm
    raw = iv * 77871 / (77871 + mat)
    return int(round(raw * 128 / 131))          # stored as 'pos' with psqt = 0, so blend() gives raw


def library_rows(recs: list[dict], split: str = "train") -> list[tuple[chess.Board, int, int]]:
    out = []
    for i, r in enumerate(recs):
        lab = r.get("label")
        if r.get("split") != split or not lab or lab["lesson"] != "evaluation":
            continue
        deep = r["analysis"]["deep"]
        root = chess.Board(r["position"]["fen"])
        for mv, score, pv in ((r["moves"]["investigated"], deep["investigated"], deep.get("pv_investigated") or []),
                              (r["moves"]["ours"], deep["ours"], deep.get("pv_ours") or [])):
            if mv is None or score is None:
                continue
            b = root.copy(stack=False)
            b.push_uci(mv)
            # walk the deep PV through checks and captures to a quiet position, where a static
            # eval can be compared with a search score; drop the child if the PV ends first
            sign, k = -1, 0
            while not b.is_game_over() and k < len(pv) and (b.is_check() or b.is_capture(chess.Move.from_uci(pv[k]))):
                b.push_uci(pv[k]); k += 1; sign = -sign
            if b.is_check() or b.is_game_over() or (k < len(pv) and b.is_capture(chess.Move.from_uci(pv[k]))):
                continue
            if k == len(pv) and k > 0 and any(b.is_capture(m) for m in b.legal_moves if b.piece_at(m.to_square)
                                              and b.piece_at(m.to_square).piece_type > b.piece_at(m.from_square).piece_type):
                continue
            out.append((b, raw_target(sign * score, b), i))
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="league.train_eval_data")
    ap.add_argument("--library", required=True)
    ap.add_argument("--distill", required=True, help="e1b/data.py npz (--teacher big), games outside the library")
    ap.add_argument("--chesslab", required=True, help="chess lab checkout (for nnuec.sf18)")
    ap.add_argument("--share", type=float, default=0.2)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    import numpy as np
    sys.path.insert(0, a.chesslab)
    from nnuec import sf18
    recs = [json.loads(l) for l in open(a.library)]
    rows = library_rows(recs)
    d = dict(np.load(a.distill))
    nd = len(d["psqt"])
    rep = max(1, round(a.share / (1 - a.share) * nd / len(rows)))
    n = len(rows)
    W = np.full((n, 32), -1, d["W"].dtype)
    B = np.full((n, 32), -1, d["B"].dtype)
    stm = np.zeros(n, np.int8); bucket = np.zeros(n, np.int8)
    pos = np.zeros(n, np.int32); game = np.zeros(n, np.int32); pieces = np.zeros(n, np.int8)
    g0 = int(d["game"].max()) + 1
    for i, (b, t, rid) in enumerate(rows):
        w, bl = sf18.halfka_indices(b)
        W[i, :len(w)] = w; B[i, :len(bl)] = bl
        stm[i] = 1 if b.turn else 0
        bucket[i] = (len(b.piece_map()) - 1) // 4
        pos[i] = t; game[i] = g0 + rid; pieces[i] = len(b.piece_map())
    phase = np.where(pieces - 2 >= 26, 0, np.where(pieces - 2 >= 12, 1, 2)).astype(np.int8)
    lib = {"W": W, "B": B, "stm": stm, "bucket": bucket, "game": game, "phase": phase,
           "check": np.zeros(n, np.bool_), "pieces": pieces, "psqt": np.zeros(n, np.int32), "pos": pos}
    out = {}
    for k, v in lib.items():
        out[k] = np.concatenate([d[k]] + [v] * rep)
    out["teacher"] = np.array("big+library")
    out["source"] = np.concatenate([np.zeros(nd, np.int8)] + [np.ones(n, np.int8)] * rep)
    np.savez_compressed(a.out, **out)
    info = {"distill_rows": nd, "library_positions": n, "library_records": len({r[2] for r in rows}),
            "repeat": rep, "library_share": round(n * rep / (nd + n * rep), 3)}
    json.dump(info, open(a.out + ".json", "w"), indent=1)
    print(json.dumps(info))


if __name__ == "__main__":
    main()
