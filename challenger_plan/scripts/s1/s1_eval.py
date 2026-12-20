"""S1 static tier: per phase (end / mid / other by non-pawn material), for each net:
 err_big   win-prob error vs the big net's static eval
 err_srch  win-prob error vs the binpack's 5000-node search score
 brier     (wp - game result)^2, result from side to move
 tb_acc    <=5-piece positions: sign agreement with Syzygy WDL (win / draw band |eval|<100 internal / loss)
 sibling   Spearman of children's evals (model vs big net), 2000 positions per phase
 transition mean |eval(parent) - max_child(-eval(child))|, model and big net
 depth     go depth 1..10 in Stockfish with the net: mean |score change| between depths, sign flips (500 per phase)
usage: s1_eval.py OUT.json NAME=net[@sfbin] ..."""
import json, random, subprocess, sys
import chess, chess.syzygy, numpy as np, torch
sys.path.insert(0, "/tmp/rv/cel3")
from nnuec import sf18
from e1b.train import Student, blend, PAD
from e1.evalerr import raw_evals
torch.set_num_threads(4)
SF = "/tmp/clh/sf18/src/stockfish"; BIG = "/tmp/clh/nets/nn-c288c895ea92.nnue"; K0 = "/tmp/clh/nets/nn-37f18f62d772.nnue"
VAL = {chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
def npm(b): return sum(VAL.get(p.piece_type, 0) for p in b.piece_map().values())
def phase(b):
    n = npm(b); return "end" if n <= 16 else ("mid" if 20 <= n <= 50 else "other")
def feats(boards):
    W = np.full((len(boards), 32), PAD, np.int64); B = W.copy()
    for i, b in enumerate(boards):
        w, bl = sf18.halfka_indices(b); W[i, :len(w)] = w; B[i, :len(bl)] = bl
    stm = np.array([1 if b.turn else 0 for b in boards]); bk = np.array([(len(b.piece_map()) - 1) // 4 for b in boards])
    return [torch.from_numpy(x) for x in (W, B, stm, bk)]
def model_eval(m, F):
    out = []
    with torch.no_grad():
        for s in range(0, len(F[0]), 8192):
            out.append(blend(*m(*(x[s:s + 8192] for x in F))))
    return torch.cat(out).numpy()
def big_eval(boards):
    r = raw_evals(SF, [b.fen() for b in boards], BIG, K0); return (125 * r[:, 0] + 131 * r[:, 1]) / 128
wp = lambda x: 1 / (1 + np.exp(-np.asarray(x, float) / 400))
rng = random.Random(870201)
rows = [l.rstrip("\n").split("\t") for l in open("/tmp/ds1/region2.tsv")]
rng.shuffle(rows); rows = rows[:60000]
boards = [chess.Board(r[1]) for r in rows]
ph = np.array([phase(b) for b in boards]); srch = np.array([int(r[2]) for r in rows]); res = np.array([int(r[3]) for r in rows])
bigv = big_eval(boards); F = feats(boards)
tbb = [chess.Board(l.strip()) for l in open("/tmp/s1/tb5.fen")][:20000]
tb = chess.syzygy.open_tablebase("/tmp/syzygy"); wdl = np.array([np.sign(tb.probe_wdl(b)) for b in tbb]); Ftb = feats(tbb)
sib_idx = {p: [i for i in range(len(boards)) if ph[i] == p][:2000] for p in ("end", "mid", "other")}
kids, owner = [], []
for p, ix in sib_idx.items():
    for i in ix:
        for mv in boards[i].legal_moves:
            c = boards[i].copy(stack=False); c.push(mv); kids.append(c); owner.append(i)
owner = np.array(owner); Fk = feats(kids); bigk = big_eval(kids)
def spearman(a, b):
    if len(a) < 3: return np.nan
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b)); return np.corrcoef(ra, rb)[0, 1]
def sib_trans(ev_parent, ev_kids):
    out = {}
    for p, ix in sib_idx.items():
        sp, tr = [], []
        for i in ix:
            k = owner == i
            if k.sum() == 0: continue
            sp.append(spearman(ev_kids[k], bigk[k])); tr.append(abs(ev_parent[i] - np.max(-ev_kids[k])))
        out[p] = {"sibling_spearman": round(float(np.nanmean(sp)), 4), "transition_gap": round(float(np.median(tr)), 1)}
    return out
dep_idx = {p: ix[:500] for p, ix in sib_idx.items()}
def depth_stab(sfbin, net):
    out = {}
    for p, ix in dep_idx.items():
        cmds = f"setoption name EvalFileSmall value {net}\nsetoption name Hash value 16\nisready\n"
        for i in ix: cmds += f"ucinewgame\nposition fen {boards[i].fen()}\ngo depth 10\n"
        cmds += "quit\n"
        txt = subprocess.run([sfbin], input=cmds, capture_output=True, text=True, env={"CHESSLAB_NET": "small"}).stdout
        chg, flips, cur = [], 0, []
        for line in txt.splitlines():
            if line.startswith("info depth") and " score cp " in line and "lowerbound" not in line and "upperbound" not in line:
                t = line.split(); d = int(t[2]); s = int(t[t.index("cp") + 1])
                if d == 1: cur = []
                if cur and cur[-1][0] == d: cur[-1] = (d, s)
                else: cur.append((d, s))
            elif line.startswith("bestmove") and cur:
                sc = [s for _, s in cur]; chg += [abs(a - b) for a, b in zip(sc, sc[1:])]
                flips += sum(1 for a, b in zip(sc, sc[1:]) if (a > 0) != (b > 0) and max(abs(a), abs(b)) > 20); cur = []
        out[p] = {"mean_abs_change_cp": round(float(np.mean(chg)), 2), "sign_flips_per_pos": round(flips / len(ix), 3)}
    return out
report = {"n": len(boards), "phase_counts": {p: int((ph == p).sum()) for p in ("end", "mid", "other")},
          "bignet": sib_trans(bigv, bigk)}
for spec in sys.argv[2:]:
    name, rest = spec.split("=", 1); net, sfbin = (rest.split("@") + [SF])[:2]
    m = Student(sf18.load(net).t, "none", 64); m.eval()
    ev = model_eval(m, F); evk = model_eval(m, Fk); evtb = model_eval(m, Ftb)
    r = {}
    for p in ("end", "mid", "other", "all"):
        k = np.ones(len(ev), bool) if p == "all" else ph == p
        r[p] = {"err_big": round(float(np.abs(wp(ev[k]) - wp(bigv[k])).mean()), 4),
                "err_srch": round(float(np.abs(wp(ev[k]) - wp(srch[k])).mean()), 4),
                "brier": round(float(((wp(ev[k]) - (res[k] + 1) / 2) ** 2).mean()), 4)}
    pred = np.where(evtb > 100, 1, np.where(evtb < -100, -1, 0)); r["tb5_acc"] = round(float((pred == wdl).mean()), 4)
    r["consistency"] = sib_trans(ev, evk); r["depth"] = depth_stab(sfbin, net)
    report[name] = r; print(name, json.dumps(r), flush=True)
json.dump(report, open(sys.argv[1], "w"), indent=1)
