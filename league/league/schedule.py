"""League scheduling: pairings x conditions x levels x opening sets x seeds -> matches.

Every pairing is planned under both equal_nodes and equal_time (plus `native` where an
engine declares one). A level an engine cannot afford on this hardware is recorded as
skipped with the reason, so the report shows the hole instead of hiding it.

Run layout ($LEAGUE_HOME/runs/<condition>/<level tag>/<a>__vs__<b>/<set>-<seed>/) holds the
Challenger Lab's match records. index.jsonl (one line per finished match) is the league's
table of contents, and what fingerprinting (E2) reads: engine ids, families, configs,
condition and the run directory of every game.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

from challenger import config as ch_config
from challenger.__main__ import _paths, _plan
from challenger.competitions import machine_nps
from challenger.match import MatchSpec, run as run_match
from challenger.openings import Pools

from .roster import Roster, condition_tag, runnable

ROLE = "search"     # the league never touches dev_heldout or final openings


@dataclass
class Planned:
    a: str
    b: str
    condition: str
    level: object
    oset: str
    seed: int
    pairs: int
    skip: str | None = None

    @property
    def tag(self) -> str:
        return condition_tag(self.condition, self.level)

    def rel(self) -> str:
        return os.path.join(self.condition, self.tag, f"{self.a}__vs__{self.b}", f"{self.oset}-{self.seed}")


def plan(roster: Roster, pairings: list[tuple[str, str]], conditions: list[str], levels: dict, sets: list[str],
         seeds: list[int], pairs: int) -> list[Planned]:
    out = []
    for a, b in pairings:
        for c in conditions:
            lv = levels.get(c) if c != "native" else [None]
            for level in lv:
                why = None
                if c == "native":
                    na, nb = roster.entries[a].native, roster.entries[b].native
                    if not (na or nb):
                        continue                      # native only applies when someone declares it
                else:
                    why = runnable(roster.entries[a], c, level) or runnable(roster.entries[b], c, level)
                for oset in sets:
                    for seed in seeds:
                        out.append(Planned(a, b, c, level, oset, seed, pairs, why))
    return out


def _native_engine(roster: Roster, eid: str, nps):
    """In the `native` condition an engine without a native limit plays at the lowest
    equal_nodes level (its opponent is the one being measured in its own mode)."""
    e = roster.entries[eid]
    if e.native:
        return roster.engine(eid, "native")
    lv = roster.cfg["conditions"]["equal_nodes"]["levels"][0]
    return roster.engine(eid, "equal_nodes", lv, nps).renamed(f"{eid}@native-n{lv}")


def execute(roster: Roster, todo: list[Planned], concurrency: int, log=print, dry_run: bool = False) -> list[dict]:
    H = os.environ.get("LEAGUE_HOME") or os.path.expanduser("~/league-work")
    P = _paths(ch_config.home())
    pools = Pools(P["pools"], _plan(roster.ch_cfg, P), None)
    nps = machine_nps(roster.sf, ch_config.home())
    fc_commit = roster.ch_cfg["fastchess"]["commit"]
    rows = []
    index = os.path.join(H, "index.jsonl")
    os.makedirs(H, exist_ok=True)
    for p in todo:
        d = os.path.join(H, "runs", p.rel())
        row = {"run": d, "a": p.a, "b": p.b, "condition": p.condition, "level": p.level, "tag": p.tag,
               "oset": p.oset, "seed": p.seed, "role": ROLE,
               "a_info": roster.describe(p.a), "b_info": roster.describe(p.b),
               "units_differ": roster.entries[p.a].unit_class != roster.entries[p.b].unit_class
               and p.condition == "equal_nodes"}
        if p.skip:
            row["skipped"] = p.skip
            log(f"skip {p.rel()}: {p.skip}")
            rows.append(row)
            continue
        if os.path.exists(os.path.join(d, "result.json")):
            log(f"done {p.rel()}")
            rows.append({**row, "result": json.load(open(os.path.join(d, "result.json")))})
            continue
        if p.condition == "native":
            ea, eb = _native_engine(roster, p.a, nps), _native_engine(roster, p.b, nps)
        else:
            ea, eb = roster.engine(p.a, p.condition, p.level, nps), roster.engine(p.b, p.condition, p.level, nps)
        fens = pools.sample(p.oset, ROLE, p.pairs, p.seed)
        timed = p.condition == "equal_time"
        conc = min(concurrency, max(1, (os.cpu_count() or 1) - (1 if timed else 0)))
        spec = MatchSpec(ea, eb, fens, p.oset, ROLE, p.seed, concurrency=conc, threads_per_game=1,
                         label=f"league/{p.rel()}", competition=f"league:{p.condition}")
        if dry_run:
            log(f"would run {p.rel()}: {ea.name} vs {eb.name}, {len(fens)} pairs, concurrency {conc}")
            continue
        log(f"run {p.rel()}: {ea.name} vs {eb.name}, {len(fens)} pairs, concurrency {conc}")
        t = time.time()
        res = run_match(spec, d, P["fastchess"], fastchess_commit=fc_commit,
                        extra_manifest={"league": {**{k: v for k, v in row.items() if k != "run"},
                                                   "machine_nps": nps}})
        log(f"  {time.time() - t:.0f}s  {p.a} vs {p.b}: {elo_text(res.get('elo'))}  "
            f"incomplete {res.get('incomplete_pairs')}")
        row["result"] = res
        with open(index, "a") as f:
            f.write(json.dumps(row) + "\n")
        rows.append(row)
    return rows


def _f(x) -> str:
    return x if isinstance(x, str) else f"{x:+.0f}"


def elo_text(e: dict | None) -> str:
    if not e:
        return "no complete pairs"
    return f"Elo {_f(e['elo'])} [{_f(e['elo_lo'])}, {_f(e['elo_hi'])}], {e['pairs']} pairs, W{e['wins']} D{e['draws']} L{e['losses']}"


def read_index(home: str) -> list[dict]:
    p = os.path.join(home, "index.jsonl")
    if not os.path.exists(p):
        return []
    rows = {}
    for line in open(p):
        if line.strip():
            r = json.loads(line)
            rows[r["run"]] = r          # last write wins (a rerun replaces)
    return list(rows.values())
