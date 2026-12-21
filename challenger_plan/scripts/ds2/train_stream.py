"""Streaming student training for DS2: many tens of millions of positions read from feat.cpp
record files (+ big-net label .npy) one chunk at a time, so the whole set never sits in RAM.
Same model, optimiser groups, loss and export as e1b/train.py (scheme none).

Targets (win-probability space, scale 400):
  big          sig(big)                                   (as D1/N1b/DS1)
  search:A     (1-A) sig(big) + A sig(5000-node search score)
  result:B     (1-B) sig(big) + B (game result + 1) / 2
Validation: whole games with game % 20 == 0 (per source), 300k of them, never trained on.

python3 train_stream.py --src BIN:LAB1,LAB2[:LIMIT] ... --net init.nnue --target big --out DIR
"""
import argparse, json, os, sys, time
import numpy as np, torch
sys.path.insert(0, "/tmp/rv/cel3")
from nnuec import sf18
from e1b.train import Student, blend, PAD

DT = np.dtype([("game", "<i4"), ("score", "<i2"), ("result", "i1"), ("ply", "<i2"), ("stm", "i1"), ("bucket", "i1"),
               ("pieces", "i1"), ("W", "<i2", 32), ("B", "<i2", 32)])
ap = argparse.ArgumentParser()
ap.add_argument("--src", nargs="+", required=True); ap.add_argument("--net", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--target", default="big"); ap.add_argument("--epochs", type=float, default=1.0)
ap.add_argument("--chunk", type=int, default=15_000_000); ap.add_argument("--batch", type=int, default=4096)
ap.add_argument("--lr-ft", type=float, default=0.05); ap.add_argument("--lr-dense", type=float, default=0.02); ap.add_argument("--lr-psqt", type=float, default=1.0)
ap.add_argument("--threads", type=int, default=4); ap.add_argument("--order-seed", type=int, default=0); ap.add_argument("--val-n", type=int, default=300_000)
a = ap.parse_args()
torch.set_num_threads(a.threads); torch.manual_seed(a.order_seed); rng = np.random.default_rng(a.order_seed)
os.makedirs(a.out, exist_ok=True)
sig = lambda x: torch.sigmoid(x / 400)
kind, _, par = a.target.partition(":"); par = float(par) if par else 0.0

srcs = []
for s in a.src:
    parts = s.split(":"); rec = np.memmap(parts[0], DT, mode="r")
    lab = np.concatenate([np.load(p, mmap_mode="r") for p in parts[1].split(",")]) if parts[1] else None
    lim = int(parts[2]) if len(parts) > 2 and parts[2] else None      # use only the first LIM records
    if lim: rec, lab = rec[:lim], lab[:lim]
    srcs.append((rec, lab, 0))
    assert lab is None or len(lab) == len(rec), s

def tensors(rec, lab, idx):
    r = rec[idx]; l = lab[idx]
    W = torch.from_numpy(np.asarray(r["W"]).astype(np.int16)); W[W < 0] = PAD
    B = torch.from_numpy(np.asarray(r["B"]).astype(np.int16)); B[B < 0] = PAD
    big = torch.from_numpy(blend(l[:, 0].astype(np.float32), l[:, 1].astype(np.float32)))
    t = sig(big)
    if kind == "search": t = (1 - par) * t + par * sig(torch.from_numpy(np.asarray(r["score"]).astype(np.float32)))
    elif kind == "result": t = (1 - par) * t + par * (torch.from_numpy(np.asarray(r["result"]).astype(np.float32)) + 1) / 2
    elif kind != "big": raise SystemExit("unknown target " + a.target)
    return (W, B, torch.from_numpy(np.asarray(r["stm"]).astype(np.int64)), torch.from_numpy(np.asarray(r["bucket"]).astype(np.int64)), t, big)

# validation: whole games (game % 20 == 0), sampled evenly across sources
val, chunks = [], []
for si, (rec, lab, off) in enumerate(srcs):
    g = np.asarray(rec["game"]); isv = (g % 20) == 0
    vi = np.flatnonzero(isv); vi = np.sort(rng.choice(vi, min(len(vi), a.val_n // len(srcs)), replace=False))
    val.append(tensors(rec, lab, vi))
    tr = np.flatnonzero(~isv)
    for c0 in range(0, len(tr), a.chunk): chunks.append((si, tr[c0:c0 + a.chunk]))
V = [torch.cat([v[k] for v in val]) for k in range(6)]
ntrain = sum(len(c[1]) for c in chunks)
print(json.dumps({"train": int(ntrain), "val": int(len(V[0])), "chunks": len(chunks), "target": a.target}), flush=True)

base = sf18.load(a.net)
m = Student(base.t, "none", 64)
opt = torch.optim.Adam([{"params": [m.ft_w], "lr": a.lr_ft}, {"params": [m.ft_b, m.b0, m.b1, m.b2], "lr": a.lr_dense * 10},
                        {"params": [m.w0, m.w1, m.w2], "lr": a.lr_dense}, {"params": [m.psqt], "lr": a.lr_psqt}])
steps = int(a.epochs * ntrain / a.batch)
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)

def evaluate():
    with torch.no_grad():
        e, eb = [], []
        for s0 in range(0, len(V[0]), 16384):
            sl = slice(s0, s0 + 16384)
            p = blend(*m(V[0][sl].long(), V[1][sl].long(), V[2][sl], V[3][sl]))
            e.append((sig(p) - V[4][sl]).abs()); eb.append((sig(p) - sig(V[5][sl])).abs())
        return {"val_target_err": float(torch.cat(e).mean()), "val_wp_err_big": float(torch.cat(eb).mean())}

log = [{"step": 0, **evaluate()}]; print(json.dumps(log[-1]), flush=True)
t0 = time.time(); step = 0; ep = 0
while step < steps:
    for ci in rng.permutation(len(chunks)):
        si, idx = chunks[ci]; rec, lab, _ = srcs[si]
        W, B, stm, bk, tgt, _ = tensors(rec, lab, idx)
        perm = torch.from_numpy(rng.permutation(len(idx)))
        for b0 in range(0, len(idx) - a.batch + 1, a.batch):
            j = perm[b0:b0 + a.batch]
            p, q = m(W[j].long(), B[j].long(), stm[j], bk[j])
            loss = ((sig(blend(p, q)) - tgt[j]) ** 2).mean()
            opt.zero_grad(); loss.backward(); opt.step(); sched.step(); step += 1
            if step % 1000 == 0 or step == steps:
                log.append({"step": step, "loss": float(loss.detach()), **evaluate(), "sec": round(time.time() - t0)}); print(json.dumps(log[-1]), flush=True)
            if step >= steps: break
        del W, B, stm, bk, tgt
        if step >= steps: break
    ep += 1
torch.save(m.state_dict(), os.path.join(a.out, "student.pt"))
net, entries = m.export(base)
name = sf18.save(net, os.path.join(a.out, "net.nnue"))
json.dump({"args": vars(a), "log": log, "sf_name": name}, open(os.path.join(a.out, "train.json"), "w"), indent=1)
print(name)
