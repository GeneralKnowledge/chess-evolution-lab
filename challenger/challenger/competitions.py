"""The three competitions, each a set of paired matches with 95% intervals.

A  equal_hardware  same machine, same time control, same threads and hash for both.
                   Closest to "someone opens Stockfish next to our engine".
B  equal_compute   same search budget for both: equal nodes when both engines count
                   nodes the way Stockfish does, otherwise equal single-thread time
                   scaled by this machine's speed (so results transfer between
                   machines). Measures algorithmic progress.
C  max_strength    each engine in its strongest declared configuration. Resources
                   differ and are recorded; this is the long-term ambition, not a fair
                   fight.

A claim of "beats Stockfish" in a competition needs the 95% lower bound above zero
against every listed opponent, on every opening set, on the final (unseen) role.
"""

from __future__ import annotations

import json
import os
from dataclasses import replace

from . import config as cfgmod
from . import stats
from .engines import Candidate, Engine, Stockfish, bench_nps
from .match import MatchSpec, load_pairs, run

MODES = ("equal_hardware", "equal_compute", "max_strength")


def _sf_full(sf: Stockfish, version: str, tc: str, threads: int, hash_mb: int, name: str) -> Engine:
    return sf.engine(name, version, {"tc": tc}, {"Threads": threads, "Hash": hash_mb})


def opponents(mode: str, cfg: dict, sf: Stockfish, cand: Candidate, home: str) -> tuple[Engine, list[Engine], dict]:
    """(candidate engine, opponent engines, notes) for one competition."""
    c = cfg["competitions"][mode]
    notes = {"mode": mode, "title": c["title"]}
    if mode == "equal_hardware":
        ce = cand.engine({"tc": c["tc"]}, {"Threads": c["threads"], "Hash": c["hash"]})
        opps = [_sf_full(sf, v, c["tc"], c["threads"], c["hash"], f"{v}-tc{c['tc']}") for v in c["versions"]]
    elif mode == "equal_compute":
        rungs = cfgmod.rung_table(cfg)
        if cand.node_unit == "stockfish-ab":
            lim = {"nodes": c["nodes"]}
            notes["budget"] = f"{c['nodes']} nodes per move (both)"
        else:
            nps = machine_nps(sf, home)
            ms = max(1, round(c["normalised_ms"] * c["reference_nps"] / nps))
            lim = {"movetime": ms}
            notes["budget"] = (f"{ms} ms per move, single thread (both); {c['normalised_ms']} ms at reference "
                               f"{c['reference_nps']} nps, this machine {nps} nps")
            notes["machine_nps"] = nps
        ce = cand.engine(lim, {"Threads": c["threads"], "Hash": c["hash"]})
        opps = []
        for rid in c["opponents"]:
            r = rungs[rid]
            o = dict(cfg["ladder"].get("base", {}))
            o.update(r.get("options", {}))
            o.update({"Threads": c["threads"], "Hash": c["hash"]})
            opps.append(sf.engine(f"{rid}@{'n' + str(lim['nodes']) if 'nodes' in lim else 'mt' + str(lim['movetime'])}",
                                  r["version"], lim, o))
    elif mode == "max_strength":
        ce = cand.engine({"tc": c["tc"]}, cand.strongest or None)
        opps = [_sf_full(sf, v, c["tc"], c["opponent_threads"], c["opponent_hash"], f"{v}-max") for v in c["versions"]]
        notes["resources"] = {"candidate": ce.opts, "stockfish": {"Threads": c["opponent_threads"], "Hash": c["opponent_hash"]}}
    else:
        raise ValueError(f"unknown competition {mode}")
    return ce, opps, notes


def machine_nps(sf: Stockfish, home: str, version: str = "sf_18") -> int:
    """Single-thread `bench` nps of this machine, cached per host for the session."""
    p = os.path.join(home, "machine_nps.json")
    host = os.uname().nodename
    d = json.load(open(p)) if os.path.exists(p) else {}
    if host not in d:
        d[host] = bench_nps(sf.verify(version))
        json.dump(d, open(p, "w"))
    return d[host]


def threads_per_game(ce: Engine, opps: list[Engine]) -> int:
    return max(int(e.opts.get("Threads", 1)) for e in [ce, *opps])


def plan(mode: str, cfg: dict, sf: Stockfish, cand: Candidate, pools, role: str, seeds: list[int],
         pairs: int, sets: list[str] | None, home: str, concurrency: int, grant=None) -> tuple[list[MatchSpec], dict]:
    ce, opps, notes = opponents(mode, cfg, sf, cand, home)
    specs = []
    for oset in sets or pools.sets():
        for seed in seeds:
            fens = pools.sample(oset, role, pairs, seed, grant=grant, candidate=cand.name)
            for o in opps:
                specs.append(MatchSpec(ce, o, fens, oset, role, seed, concurrency=concurrency,
                                       threads_per_game=threads_per_game(ce, [o]), competition=mode,
                                       label=f"{mode}/{o.name}/{oset}/{role}/{seed}"))
    return specs, notes


def run_all(specs: list[MatchSpec], root: str, fastchess: str, fastchess_commit: str | None = None,
            log=print) -> list[str]:
    dirs = []
    for s in specs:
        d = os.path.join(root, s.label.replace("/", "__"))
        if os.path.exists(os.path.join(d, "result.json")):
            log(f"skip (done) {s.label}")
        else:
            log(f"run {s.label}: {len(s.openings)} pairs")
            r = run(s, d, fastchess, fastchess_commit=fastchess_commit)
            e = r.get("elo")
            log(f"  {summarise([d])['groups']['overall'] and _line(summarise([d])['groups']['overall']) if e else 'no complete pairs'}")
        dirs.append(d)
    return dirs


def _line(g: dict) -> str:
    f = lambda x: x if isinstance(x, str) else f"{x:+.1f}"
    return (f"Elo {f(g['elo'])} [95% {f(g['elo_lo'])}, {f(g['elo_hi'])}], score {g['score']:.3f}, "
            f"{g['pairs']} pairs, W{g['wins']} D{g['draws']} L{g['losses']}, ptnml {g['ptnml']}")


class MixedRuns(ValueError):
    pass


def standin_status(run_dirs: list[str]) -> bool:
    """True if every run is a stand-in, False if none is; mixing them is refused so a
    stand-in smoke result can never be pooled into a real candidate's evaluation."""
    kinds = set()
    for d in run_dirs:
        man = json.load(open(os.path.join(d, "manifest.json")))
        kinds.add("standin" in man["config"]["candidate"].get("flags", []))
    if len(kinds) > 1:
        raise MixedRuns("these runs mix stand-in and real candidates; evaluate them separately")
    return kinds == {True}


def summarise(run_dirs: list[str], notes: dict | None = None) -> dict:
    """Pooled and per-opponent / per-set / per-role Elo with 95% CI, plus the claim."""
    standin = standin_status(run_dirs) if run_dirs else False
    groups: dict[str, list[float]] = {}
    wdl: dict[str, list[int]] = {}
    incomplete = 0
    for d in run_dirs:
        for p in load_pairs(d):
            if "pair_score" not in p:
                incomplete += 1
                continue
            for k in ("overall", f"opponent:{p['opponent']}", f"set:{p['oset']}", f"role:{p['role']}",
                      f"opponent+set:{p['opponent']} @ {p['oset']}"):
                groups.setdefault(k, []).append(p["pair_score"])
                c = wdl.setdefault(k, [0, 0, 0])
                for g in p["games"]:
                    c[{1.0: 0, 0.5: 1, 0.0: 2}[g["score"]]] += 1
    out = {"notes": notes or {}, "standin": standin, "incomplete_pairs": incomplete, "groups": {}}
    for k, v in sorted(groups.items()):
        out["groups"][k] = stats.pentanomial(v, tuple(wdl[k])).as_dict()
    cells = {k: v for k, v in out["groups"].items() if k.startswith("opponent+set:")}
    lows = {k: v["elo_lo"] for k, v in cells.items()}
    final_only = set(k.split(":", 1)[1] for k in groups if k.startswith("role:")) == {"final"}
    beats = bool(cells) and all(isinstance(x, (int, float)) and x > 0 or x == "inf" for x in lows.values())
    out["claim"] = {
        "beats_every_opponent_on_every_set": beats,
        "on_final_role_only": final_only,
        "valid_superiority_claim": beats and final_only and not standin,
        "rule": "95% lower bound > 0 for every (opponent, opening set) cell, measured on the final role",
    }
    return out


def report_md(summary: dict) -> str:
    n = summary["notes"]
    lines = [f"# {n.get('title', 'Competition')}", ""]
    if summary.get("standin"):
        lines += ["> STAND-IN candidate: this checks the harness and is not evidence about our engines.", ""]
    for k in ("budget", "resources"):
        if k in n:
            lines.append(f"- {k}: {n[k]}")
    lines += ["", "| group | pairs | W-D-L | score | Elo | 95% CI |", "|---|---|---|---|---|---|"]
    for k, v in summary["groups"].items():
        def f(x):
            return x if isinstance(x, str) else f"{x:+.1f}"
        lines.append(f"| {k} | {v['pairs']} | {v['wins']}-{v['draws']}-{v['losses']} | {v['score']:.3f} | "
                     f"{f(v['elo'])} | {f(v['elo_lo'])} .. {f(v['elo_hi'])} |")
    c = summary["claim"]
    lines += ["", f"Claim: {'YES' if c['valid_superiority_claim'] else 'no'} ({c['rule']}). "
                  f"Every cell above zero: {c['beats_every_opponent_on_every_set']}; final role only: {c['on_final_role_only']}.",
              f"Incomplete pairs (crash, forfeit, illegal move): {summary['incomplete_pairs']}"]
    return "\n".join(lines) + "\n"
