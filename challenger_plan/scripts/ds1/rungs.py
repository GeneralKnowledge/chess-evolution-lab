"""all.bin + lab*.npy -> nested DS1 rungs (prefixes in file order) as uncompressed npz for train.py."""
import numpy as np
dt = np.dtype([("game", "<i4"), ("score", "<i2"), ("result", "i1"), ("ply", "<i2"), ("stm", "i1"), ("bucket", "i1"),
               ("pieces", "i1"), ("W", "<i2", 32), ("B", "<i2", 32)])
a = np.memmap("/tmp/ds1/all.bin", dt, mode="r")
lab = np.concatenate([np.load(f"/tmp/ds1/lab{i}.npy") for i in range(4)])
assert len(lab) == len(a) == 60_000_000
for n in (10_000_000, 30_000_000, 60_000_000):
    r = a[:n]; pc = np.asarray(r["pieces"])
    np.savez(f"/tmp/ds1/ds1_{n // 1_000_000}M.npz", W=np.asarray(r["W"]), B=np.asarray(r["B"]), stm=np.asarray(r["stm"]),
             bucket=np.asarray(r["bucket"]), game=np.asarray(r["game"]), pieces=pc,
             phase=np.where(pc - 2 >= 26, 0, np.where(pc - 2 >= 12, 1, 2)).astype(np.int8),
             check=np.zeros(n, bool), teacher=np.array("big"), psqt=lab[:n, 0], pos=lab[:n, 1],
             search_score=np.asarray(r["score"]), result=np.asarray(r["result"]), ply=np.asarray(r["ply"]))
    print(n, flush=True)
