"""python -m challenger <command> ...   (run from the directory that holds challenger/)

  verify                         check every pinned Stockfish (sha256 + bench)
  openings                       build role-split opening pools from the books
  match                          one candidate vs one ladder opponent
  compete MODE                   competition A/B/C (equal_hardware|equal_compute|max_strength)
  calibrate                      measure the gaps between adjacent ladder rungs
  place                          place a candidate on the calibrated ladder
  losses RUN_DIR...              collect + triage losses, run the loss analyser
  promote                        champion vs challenger promotion decision
  freeze-final                   write the immutable final benchmark manifest
  summary RUN_DIR...             pooled Elo with 95% CI over run directories
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

from evolution_core.experiments.heldout import AccessLog, FinalManifest, Grant, SeedPlan

from . import competitions, config, ladder, losses, match, promote, stats
from .engines import Candidate, Stockfish, load_candidates
from .openings import Pools, build


def _paths(home):
    return {"fastchess": os.path.join(home, "fastchess", "fastchess"), "books": os.path.join(home, "books"),
            "pools": os.path.join(home, "openings"), "runs": os.path.join(home, "runs"),
            "log": os.path.join(home, "access.jsonl"), "final": os.path.join(home, "final_manifest.json")}


def _plan(cfg, P):
    s = cfg["seeds"]
    fin = FinalManifest.load(P["final"]) if os.path.exists(P["final"]) else None
    return SeedPlan(s["search"], s["dev"], s["dev_heldout"], fin)


def _grant(role, purpose, plan):
    if role in ("dev_heldout", "final"):
        if not purpose:
            sys.exit(f"{role} openings need --purpose (it is written to the access log)")
        return Grant("challenger-cli", frozenset({role}), purpose,
                     plan.final.digest if role == "final" and plan.final else None)
    return None


def _candidate(a) -> Candidate:
    if a.candidates:
        c = load_candidates(a.candidates)
        if a.candidate not in c:
            sys.exit(f"{a.candidate} not in {a.candidates} ({sorted(c)})")
        return c[a.candidate]
    sys.exit("--candidates FILE is required")


def _stamp():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def main(argv=None):
    ap = argparse.ArgumentParser(prog="challenger")
    ap.add_argument("--config", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("verify")
    sub.add_parser("openings")

    def common(p, mode=False):
        p.add_argument("--candidates", required=True, help="TOML file with [candidates.<name>]")
        p.add_argument("--candidate", required=True)
        p.add_argument("--role", default="dev", choices=["search", "dev", "dev_heldout", "final"])
        p.add_argument("--seeds", type=int, nargs="+", default=None)
        p.add_argument("--sets", nargs="+", default=None)
        p.add_argument("--pairs", type=int, default=50, help="openings per (opponent, set, seed); games = 2x")
        p.add_argument("--concurrency", type=int, default=1)
        p.add_argument("--purpose", default="")
        p.add_argument("--out", default=None)

    p = sub.add_parser("match"); common(p)
    p.add_argument("--opponent", required=True, help="ladder rung or variant id")
    p = sub.add_parser("compete"); common(p)
    p.add_argument("mode", choices=competitions.MODES)
    p = sub.add_parser("place"); common(p)
    p.add_argument("--rungs", nargs="+", default=None)
    p.add_argument("--budget", required=True,
                   help="the candidate's own fixed limit while rungs vary, e.g. nodes=4000, depth=6, movetime=100")

    p = sub.add_parser("calibrate")
    p.add_argument("--pairs", type=int, default=50)
    p.add_argument("--seeds", type=int, nargs="+", default=[1])
    p.add_argument("--set", default="noob3")
    p.add_argument("--concurrency", type=int, default=1)
    p.add_argument("--rungs", nargs="+", default=None)

    p = sub.add_parser("losses")
    p.add_argument("runs", nargs="+")
    p.add_argument("--out", required=True)
    p.add_argument("--analyser", default=os.environ.get("CHALLENGER_ANALYSER"))

    p = sub.add_parser("analyse", help="engine-agnostic loss analysis (judge / verify / reference / deeper)")
    p.add_argument("runs", nargs="+")
    p.add_argument("--out", required=True, help="output JSON")
    p.add_argument("--judge", default="sf_18:nodes=50000", help="VERSION:LIMIT=N (pinned Stockfish)")
    p.add_argument("--verify", default="sf_17.1:nodes=50000", help="second judge, or 'none'")
    p.add_argument("--reference", default="opponent", help="'opponent', 'none' or VERSION:LIMIT=N")
    p.add_argument("--deeper", type=float, default=4.0, help="candidate replay budget multiple (0 = off)")
    p.add_argument("--syzygy", default=None)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--max-games", type=int, default=0)

    p = sub.add_parser("promote")
    p.add_argument("--h2h", nargs="+", required=True)
    p.add_argument("--champion-bench", nargs="+", required=True)
    p.add_argument("--challenger-bench", nargs="+", required=True)

    p = sub.add_parser("freeze-final")
    p.add_argument("--name", required=True)
    p.add_argument("--seeds", type=int, nargs="+", required=True)
    p.add_argument("--max-uses", type=int, default=1)

    p = sub.add_parser("summary")
    p.add_argument("runs", nargs="+")
    p.add_argument("--md", action="store_true")

    a = ap.parse_args(argv)
    cfg = config.load(a.config)
    home = config.home()
    P = _paths(home)
    sf = Stockfish(cfg, home)
    commit = cfg["fastchess"]["commit"]

    if a.cmd == "verify":
        for v in cfg["stockfish"]["versions"]:
            sf.verify(v)
            print(f"{v}: ok")
        return

    if a.cmd == "openings":
        man = build(cfg, P["books"], P["pools"])
        for s, d in man["sets"].items():
            print(s, d["unique"], {r: x["count"] for r, x in d["roles"].items()})
        return

    if a.cmd == "summary":
        dirs = sorted({d for x in a.runs for d in glob.glob(os.path.join(x, "**", "pairs.jsonl"), recursive=True)})
        s = competitions.summarise([os.path.dirname(d) for d in dirs])
        print(competitions.report_md(s) if a.md else json.dumps(s, indent=1))
        return

    if a.cmd == "losses":
        dirs = sorted({os.path.dirname(d) for x in a.runs for d in glob.glob(os.path.join(x, "**", "games.pgn"), recursive=True)})
        print(json.dumps(losses.collect(dirs, a.out, a.analyser), indent=1))
        return

    if a.cmd == "analyse":
        from . import analyse as an

        def spec(text, role):
            v, lim = text.split(":", 1)
            k, n = lim.split("=", 1)
            return an.UciSpec(f"{role}-{v}", sf.verify(v), (), (("Hash", 16), ("Threads", 1)), ((k, int(n)),))
        dirs = sorted({os.path.dirname(d) for x in a.runs for d in glob.glob(os.path.join(x, "**", "games.pgn"), recursive=True)})
        competitions.standin_status(dirs)   # refuses a mix
        ref = a.reference if a.reference in ("opponent", "none") else spec(a.reference, "reference")
        jobs = an.jobs_from_runs(dirs, spec(a.judge, "judge"),
                                 None if a.verify == "none" else spec(a.verify, "verify"),
                                 None if ref == "none" else ref, a.deeper, a.syzygy, max_games=a.max_games)
        s_ = an.run(jobs, a.out, a.workers, {k: v for k, v in vars(a).items()})
        print(json.dumps(s_, indent=1))
        return

    if a.cmd == "promote":
        exp = lambda xs: sorted({os.path.dirname(d) for x in xs for d in glob.glob(os.path.join(x, "**", "pairs.jsonl"), recursive=True)})
        pr = cfg["promotion"]
        print(json.dumps(promote.decide(exp(a.h2h), exp(a.champion_bench), exp(a.challenger_bench),
                                        pr["protected"], pr["noninferior_margin_elo"]), indent=1))
        return

    if a.cmd == "freeze-final":
        pools = json.load(open(os.path.join(P["pools"], "manifest.json")))
        ds = tuple(sorted((f"{s}/final", d["roles"]["final"]["sha256"]) for s, d in pools["sets"].items()))
        conds = tuple(sorted(cfg["promotion"]["protected"]))
        m = FinalManifest(a.name, tuple(a.seeds), ds, conds, a.max_uses)
        SeedPlan(cfg["seeds"]["search"], cfg["seeds"]["dev"], cfg["seeds"]["dev_heldout"], m)  # disjointness check
        print(m.save(P["final"]), P["final"])
        return

    plan = _plan(cfg, P)
    log = AccessLog(P["log"])
    pools = Pools(P["pools"], plan, log)

    if a.cmd == "calibrate":
        rungs = a.rungs or ladder.ladder_ids(cfg)
        root = os.path.join(P["runs"], "calibrate", _stamp())
        gaps = []
        for lo, hi in zip(rungs, rungs[1:]):
            dirs = []
            for seed in a.seeds:
                fens = pools.sample(a.set, "search", a.pairs, seed)
                spec = match.MatchSpec(ladder.rung_engine(cfg, sf, hi), ladder.rung_engine(cfg, sf, lo), fens,
                                       a.set, "search", seed, a.concurrency, label=f"{hi}_vs_{lo}_s{seed}")
                d = os.path.join(root, spec.label)
                r = match.run(spec, d, P["fastchess"], fastchess_commit=commit)
                print(f"{hi} vs {lo} seed {seed}: {stats.pentanomial([p['pair_score'] for p in match.load_pairs(d) if 'pair_score' in p]).text()}")
                dirs.append(d)
            gaps.append({"lower": lo, "upper": hi, "scores": ladder.scores_from_dirs(dirs)})
        scale = ladder.chain(gaps)
        print(json.dumps(scale, indent=1), ladder.save_scale(scale, home))
        return

    cand = _candidate(a)
    if a.seeds:
        seeds = a.seeds
    elif a.role == "final":
        if plan.final is None:
            sys.exit("no final manifest: run freeze-final first")
        seeds = list(plan.final.seeds)
    else:
        seeds = cfg["seeds"][a.role][:1]
    grant = _grant(a.role, a.purpose, plan)
    # stand-in runs live in their own tree so they are never mistaken for, or pooled
    # with, a real candidate's evaluation
    root = a.out or os.path.join(P["runs"], "standin" if cand.standin else "real", a.cmd, f"{cand.name}-{_stamp()}")

    def same_budget(opp):
        if "nodes" in opp.lim and cand.node_unit != "stockfish-ab":
            sys.exit(f"{cand.name} counts nodes as {cand.node_unit!r}, not like Stockfish: a node-limited match "
                     "would compare different units. Use a depth/time rung or `compete equal_compute`.")
        return cand.engine(opp.lim, cfg["ladder"].get("base"))

    if a.cmd == "match":
        opp = config.opponent(cfg, sf, a.opponent)
        specs = [match.MatchSpec(same_budget(opp), opp,
                                 pools.sample(s, a.role, a.pairs, seed, grant=grant, candidate=cand.name),
                                 s, a.role, seed, a.concurrency, label=f"{a.opponent}/{s}/{a.role}/{seed}")
                 for s in (a.sets or pools.sets()) for seed in seeds]
        dirs = competitions.run_all(specs, root, P["fastchess"], commit)
        print(competitions.report_md(competitions.summarise(dirs, {"title": f"{cand.name} vs {a.opponent}"})))
        return

    if a.cmd == "compete":
        specs, notes = competitions.plan(a.mode, cfg, sf, cand, pools, a.role, seeds, a.pairs, a.sets, home,
                                         a.concurrency, grant)
        dirs = competitions.run_all(specs, root, P["fastchess"], commit)
        s = competitions.summarise(dirs, notes)
        json.dump(s, open(os.path.join(root, "summary.json"), "w"), indent=1)
        md = competitions.report_md(s)
        open(os.path.join(root, "summary.md"), "w").write(md)
        print(md)
        return

    if a.cmd == "place":
        scale = ladder.load_scale(home)
        rungs = a.rungs or [r for r in ladder.ladder_ids(cfg) if scale.get(r, {}).get("elo") is not None]
        k, v = a.budget.split("=", 1)
        budget = {k: (v if k == "tc" else int(v))}
        if "nodes" in budget and cand.node_unit != "stockfish-ab":
            sys.exit(f"{cand.name} does not count nodes like Stockfish; use depth= or movetime=")
        ce = cand.engine(budget, cfg["ladder"].get("base"))
        res = {}
        for rid in rungs:
            opp = config.opponent(cfg, sf, rid)
            specs = [match.MatchSpec(ce, opp,
                                     pools.sample(s, a.role, a.pairs, seed, grant=grant, candidate=cand.name),
                                     s, a.role, seed, a.concurrency, label=f"{rid}/{s}/{a.role}/{seed}")
                     for s in (a.sets or pools.sets()) for seed in seeds]
            res[rid] = ladder.scores_from_dirs(competitions.run_all(specs, root, P["fastchess"], commit))
        out = ladder.place(scale, res)
        json.dump(out, open(os.path.join(root, "placement.json"), "w"), indent=1)
        print(json.dumps(out, indent=1))
        return


if __name__ == "__main__":
    main()
