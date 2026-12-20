"""N1b data: PGN games -> every non-check position + one copy after 1-2 random legal moves
(non-check), deduplicated within the chunk, big-net labels, game ids kept (a perturbed position
belongs to its game, so train.py's whole-game validation split stays clean).
usage: n1b_build.py PGN OUT.npz CHUNK_INDEX N_CHUNKS GAME_ID_OFFSET"""
import random, sys
import chess, chess.pgn, numpy as np
sys.path.insert(0, "/tmp/rv/cel3")
from nnuec import sf18
from e1.evalerr import raw_evals

pgn, out, ci, nc, goff = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
held = set()
for s in ("eight", "noob3", "uho"):
    for r in ("dev_heldout", "final"):
        held |= {" ".join(l.split()[:4]) for l in open(f"/tmp/chw/openings/{s}/{r}.epd") if l.strip()}
rng = random.Random(880001 + ci)
seen, fens, gids, Wl, Bl, stml, bkl, pcl = set(), [], [], [], [], [], [], []

def add(b, g):
    k = " ".join(b.fen().split()[:4])
    if b.is_check() or k in seen or k in held or b.is_game_over():
        return
    seen.add(k); fens.append(b.fen()); gids.append(g)
    w, bl = sf18.halfka_indices(b)
    Wl.append(np.pad(np.asarray(w, np.int16), (0, 32 - len(w)), constant_values=-1))
    Bl.append(np.pad(np.asarray(bl, np.int16), (0, 32 - len(bl)), constant_values=-1))
    stml.append(1 if b.turn else 0); n = len(b.piece_map()); bkl.append((n - 1) // 4); pcl.append(n)

fh = open(pgn); gi = -1
while (game := chess.pgn.read_game(fh)) is not None:
    gi += 1
    if gi % nc != ci:
        continue
    b = game.board()
    for mv in game.mainline_moves():
        b.push(mv)
        add(b, goff + gi)
        c = b.copy(stack=False)
        for _ in range(rng.choice((1, 2))):
            ms = list(c.legal_moves)
            if not ms:
                break
            c.push(rng.choice(ms))
        add(c, goff + gi)
N = len(fens)
W, B = np.stack(Wl), np.stack(Bl); del Wl, Bl
stm, bucket = np.array(stml, np.int8), np.array(bkl, np.int8)
ps, po = [], []
for s in range(0, N, 50000):
    r = raw_evals("/tmp/clh/sf18/src/stockfish", fens[s:s + 50000],
                  "/tmp/clh/nets/nn-c288c895ea92.nnue", "/tmp/clh/nets/nn-37f18f62d772.nnue")
    ps.append(r[:, 0]); po.append(r[:, 1])
pieces = np.array(pcl, np.int8)
phase = np.where(pieces - 2 >= 26, 0, np.where(pieces - 2 >= 12, 1, 2)).astype(np.int8)
np.savez_compressed(out, W=W, B=B, stm=stm, bucket=bucket, game=np.array(gids, np.int32), phase=phase,
                    check=np.zeros(N, np.bool_), pieces=pieces, teacher=np.array("big"),
                    psqt=np.concatenate(ps).astype(np.int32), pos=np.concatenate(po).astype(np.int32))
print(N, out)
