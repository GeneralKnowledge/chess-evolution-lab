"""P4a mistake set M over base.npz rows (replicates e1b/data.py row order), then
per-student training files with M oversampled to a target batch share.
usage: mistakes.py --base base.npz --pgn ... --losses a.json b.json --net D1.nnue --out DIR"""
import argparse, json, os, sys
import numpy as np, chess, chess.pgn, torch
sys.path.insert(0, "/tmp/rv/cel3")
from nnuec import sf18
from e1b.train import Student, blend, PAD

ap = argparse.ArgumentParser()
ap.add_argument("--base"); ap.add_argument("--pgn", nargs="+"); ap.add_argument("--losses", nargs="+")
ap.add_argument("--net"); ap.add_argument("--out"); ap.add_argument("--radius", type=int, default=6)
ap.add_argument("--top", type=float, default=0.10); ap.add_argument("--val-games", type=float, default=0.05)
a = ap.parse_args()
key = lambda b: " ".join(b.fen().split()[:4])
# 1. row index of every (run, round, white, ply) exactly as data.py assigns rows
seen, rowof, fenof, gid = {}, {}, {}, 0
for p in a.pgn:
    run = (os.path.basename(os.path.dirname(os.path.dirname(p))).split("-2026")[0], os.path.basename(os.path.dirname(p)))
    with open(p) as fh:
        while (g := chess.pgn.read_game(fh)) is not None:
            b = g.board(); rnd = g.headers.get("Round"); wh = g.headers.get("White")
            for ply, mv in enumerate(g.mainline_moves(), 1):
                b.push(mv); k = key(b)
                if b.is_check():
                    continue
                if k not in seen:
                    seen[k] = len(seen)
                rowof[(run, rnd, wh, ply)] = seen[k]
                fenof[(run, rnd, wh, ply)] = k
            gid += 1
d = dict(np.load(a.base)); N = len(d["psqt"])
assert len(seen) == N, (len(seen), N)
# 2. turning neighbourhoods
turn = np.zeros(N, bool); nt = 0; vok = [0, 0]
for lf in a.losses:
    for r in json.load(open(lf))["games"]:
        if r.get("turn") is None:
            continue
        cand_white = r["side"] == "white"
        nt += 1
        kk = (("d1-small", r["run"]), str(r["round"]), "d1-small" if cand_white else r["opponent"], r["turn"])
        if kk in fenof:
            vok[0] += fenof[kk] == " ".join(r["fen"].split()[:4]); vok[1] += 1
        # candidate name is not stored per game; the White header is the candidate when it played white
        for whname in ([n for n in ("d1-small",) ] if cand_white else [r["opponent"]]):
            for dp in range(-a.radius, a.radius + 1):
                i = rowof.get((("d1-small", r["run"]), str(r["round"]), whname, r["turn"] + dp))
                if i is not None:
                    turn[i] = True
# 3. disagreement: D1 vs big-net target, win-probability units, top share
base = sf18.load(a.net); m = Student(base.t, "none", 64); m.eval()
W = torch.from_numpy(d["W"].astype(np.int64)); W[W < 0] = PAD
B = torch.from_numpy(d["B"].astype(np.int64)); B[B < 0] = PAD
stm = torch.from_numpy(d["stm"].astype(np.int64)); bk = torch.from_numpy(d["bucket"].astype(np.int64))
tgt = torch.from_numpy(blend(d["psqt"].astype(np.float32), d["pos"].astype(np.float32)))
err = torch.empty(N)
with torch.no_grad():
    for s in range(0, N, 32768):
        p, q = m(W[s:s+32768], B[s:s+32768], stm[s:s+32768], bk[s:s+32768])
        err[s:s+32768] = (torch.sigmoid(blend(p, q) / 400) - torch.sigmoid(tgt[s:s+32768] / 400)).abs()
err = err.numpy(); dis = err >= np.quantile(err, 1 - a.top)
M = turn | dis
# 4. same validation split as train.py
games = np.unique(d["game"]); rng = np.random.default_rng(0)
held = set(rng.choice(games, size=max(1, int(len(games) * a.val_games)), replace=False).tolist())
is_val = np.isin(d["game"], list(held))
os.makedirs(a.out, exist_ok=True)
info = {"fen_check": vok, "N": int(N), "turning_points": nt, "turn_rows": int(turn.sum()), "dis_rows": int(dis.sum()), "M_rows": int(M.sum()),
        "M_train": int((M & ~is_val).sum()), "train": int((~is_val).sum()), "val": int(is_val.sum()),
        "d1_wp_err_all_val": float(err[is_val].mean()), "d1_wp_err_M_val": float(err[is_val & M].mean()),
        "natural_M_share_train": float((M & ~is_val).sum() / (~is_val).sum())}
np.save(os.path.join(a.out, "M.npy"), M); np.save(os.path.join(a.out, "isval.npy"), is_val)
for w in (0.25, 0.5):
    mt = np.flatnonzero(M & ~is_val); b = int((~is_val).sum()) - len(mt)
    k = max(0, int(round(w * b / (1 - w) / len(mt))) - 1)   # extra copies beyond the one already there
    idx = np.concatenate([np.arange(N), np.repeat(mt, k)])
    out = {kk: (v[idx] if v.ndim and len(v) == N else v) for kk, v in d.items()}
    np.savez(os.path.join(a.out, f"w{int(w*100)}.npz"), **out)
    tr_rows = int((~is_val).sum()) + len(mt) * k
    info[f"w{int(w*100)}"] = {"copies": k + 1, "train_rows": tr_rows, "M_share": (len(mt) * (k + 1)) / tr_rows}
print(json.dumps(info, indent=1)); json.dump(info, open(os.path.join(a.out, "mistakes.json"), "w"), indent=1)
