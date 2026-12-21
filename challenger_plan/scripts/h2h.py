"""Student vs reference head-to-head (both small-net mode, fixed nodes), openings sampled from
Challenger Lab's role pools (dev_heldout through a logged grant). Paired, colours reversed,
openings played in order (no repeats).
usage: h2h.py --role search --seed 830001 --per-set 100 --cand NAME=net --ref D1=net --out DIR [--purpose P]"""
import argparse, json, os, subprocess, sys, time
sys.path.insert(0, "/tmp/rv/chess-evolution-lab/challenger"); sys.path.insert(0, "/tmp/rv/cel3")
from challenger import config
from challenger.__main__ import _plan, _grant, _paths
from challenger.openings import Pools
from evolution_core.experiments.heldout import AccessLog
from e1.match import parse, wrapper
ap = argparse.ArgumentParser()
ap.add_argument("--role"); ap.add_argument("--seed", type=int); ap.add_argument("--per-set", type=int)
ap.add_argument("--cand"); ap.add_argument("--ref"); ap.add_argument("--out"); ap.add_argument("--purpose")
ap.add_argument("--nodes", type=int, default=20000); ap.add_argument("--conc", type=int, default=4)
ap.add_argument("--sf", default="/tmp/clh/sf18/src/stockfish")
ap.add_argument("--cand-sf"); ap.add_argument("--ref-sf")   # per-engine binary (wide nets need a wide build)
ap.add_argument("--ref-mode", default="small")             # small | big (109 MB reference) | stock (official binary); net arg ignored unless small
ap.add_argument("--tc")
ap.add_argument("--book"); ap.add_argument("--pairs", type=int)  # own start-position file (not a Challenger pool)                                    # e.g. 10+0.1 (equal time); default = fixed nodes
a = ap.parse_args()
cfg = config.load(); P = _paths(config.home()); plan = _plan(cfg, P)
pools = Pools(P["pools"], plan, AccessLog(P["log"]))
cname = a.cand.split("=")[0]
ops = []
if a.book:
    import random
    lines = [l.strip() for l in open(a.book) if l.strip()]
    ops = random.Random(a.seed).sample(lines, a.pairs)
else:
    grant = _grant(a.role, a.purpose, plan)
    for s in pools.sets():
        ops += pools.sample(s, a.role, a.per_set, a.seed, grant=grant, candidate=cname)
os.makedirs(a.out, exist_ok=True)
book = os.path.join(a.out, "openings.epd"); open(book, "w").write("\n".join(ops) + "\n")
eng = []
for tag, spec, sf, mode in (("ref", a.ref, a.ref_sf or a.sf, a.ref_mode), ("cand", a.cand, a.cand_sf or a.sf, "small")):
    n, net = spec.split("=", 1)
    # mode stock = the binary as shipped (official Stockfish, dual nets), no env, net arg ignored
    w = os.path.abspath(sf) if mode == "stock" else wrapper(os.path.join(a.out, f"sf-{tag}.sh"), os.path.abspath(sf), mode)
    eng += ["-engine", f"cmd={w}", f"name={n}"] + ([f"option.EvalFileSmall={os.path.abspath(net)}"] if mode == "small" else [])
lim = [f"tc={a.tc}"] if a.tc else ["tc=inf", f"nodes={a.nodes}"]
cmd = [P["fastchess"], *eng, "-each", *lim, "option.Threads=1", "option.Hash=16",
       "-openings", f"file={book}", "format=epd", "order=sequential",
       "-games", "2", "-rounds", str(len(ops)), "-repeat", "-concurrency", str(a.conc),
       "-report", "penta=true", "-pgnout", f"file={os.path.join(a.out, 'games.pgn')}", "nodes=true", "-recover"]
t = time.time(); p = subprocess.run(cmd, capture_output=True, text=True, cwd=a.out)
log = p.stdout + p.stderr; open(os.path.join(a.out, "fastchess.log"), "w").write(log)
res = parse(log); res.update(book=a.book, cand=a.cand, ref=a.ref, role=a.role, seed=a.seed, pairs=len(ops), nodes=None if a.tc else a.nodes, tc=a.tc, ref_mode=a.ref_mode,
                             seconds=round(time.time() - t, 1), purpose=a.purpose)
for k in ("elo", "nelo"):
    if k in res: res[f"{k}_cand_vs_ref"] = -res[k]
json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k not in ("cmd",)}))
