"""Big-net labels for lines [lo, hi) of a FEN file -> OUT.npy (int32, columns psqt, pos)."""
import sys, numpy as np
sys.path.insert(0, "/tmp/rv/cel3")
from e1.evalerr import raw_evals
fen, lo, hi, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
res = np.zeros((hi - lo, 2), np.int32); buf = []; k = 0
def flush():
    global k, buf
    r = raw_evals("/tmp/clh/sf18/src/stockfish", buf, "/tmp/clh/nets/nn-c288c895ea92.nnue", "/tmp/clh/nets/nn-37f18f62d772.nnue")
    res[k:k + len(buf)] = r[:, :2]; k += len(buf); buf = []
with open(fen) as f:
    for i, line in enumerate(f):
        if i < lo: continue
        if i >= hi: break
        buf.append(line.rstrip("\n"))
        if len(buf) == 200000: flush()
if buf: flush()
assert k == hi - lo
np.save(out, res); print(out, k)
