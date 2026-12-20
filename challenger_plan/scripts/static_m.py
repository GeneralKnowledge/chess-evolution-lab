import sys, json, numpy as np, torch
sys.path.insert(0, "/tmp/rv/cel3")
from nnuec import sf18
from e1b.train import Student, blend, PAD
torch.set_num_threads(1)
d = np.load("/tmp/p4/base.npz"); M = np.load("/tmp/p4/M/M.npy"); V = np.load("/tmp/p4/M/isval.npy")
idx = np.flatnonzero(V)
W = torch.from_numpy(d["W"][idx].astype(np.int64)); W[W < 0] = PAD
B = torch.from_numpy(d["B"][idx].astype(np.int64)); B[B < 0] = PAD
stm = torch.from_numpy(d["stm"][idx].astype(np.int64)); bk = torch.from_numpy(d["bucket"][idx].astype(np.int64))
tgt = torch.from_numpy(blend(d["psqt"][idx].astype(np.float32), d["pos"][idx].astype(np.float32)))
inM = torch.from_numpy(M[idx])
out = {}
nets = {"D1": "/mnt/project-files/chess-nets/D1-g1-Gp.nnue", **{n: f"/tmp/p4/students/{n}/net.nnue" for n in "S0 S0L S25 S25h S25L S50 S50h S50L".split()}}
for n, p in nets.items():
    m = Student(sf18.load(p).t, "none", 64); m.eval()
    with torch.no_grad():
        e = torch.cat([(torch.sigmoid(blend(*m(W[s:s+32768], B[s:s+32768], stm[s:s+32768], bk[s:s+32768])) / 400) - torch.sigmoid(tgt[s:s+32768] / 400)).abs() for s in range(0, len(idx), 32768)])
    out[n] = {"all": round(float(e.mean()), 4), "inM": round(float(e[inM].mean()), 4), "notM": round(float(e[~inM].mean()), 4)}
    print(n, out[n], flush=True)
json.dump(out, open("/tmp/p4/static.json", "w"), indent=1)
