"""python -m league <command> ...   (run from league/, with ../challenger on PYTHONPATH)

  roster                     list the engines, their families, units and what is missing
  play                       our engines vs the league under equal_nodes AND equal_time
  standings                  pooled results per pairing and condition, with the speed gap
  diagnose                   E1 diagnostic report over finished league runs
  ideas                      E3: build Chess Ideas Library records (ideas/1) from a diagnosis
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from challenger import config as ch_config
from challenger.analyse import UciSpec

from . import diagnose, schedule, standings
from .roster import CONDITIONS, Roster, home


def _csv(x):
    return [s for s in (x or "").split(",") if s]


def _spec(text: str, name: str, sf) -> UciSpec | None:
    """'sf_18:nodes=50000' -> an official pinned Stockfish at that budget; 'none' -> None."""
    if text == "none":
        return None
    ver, _, lim = text.partition(":")
    k, _, v = lim.partition("=")
    return UciSpec(name, sf.verify(ver), (), (("Hash", 16), ("Threads", 1)), ((k, int(v)),))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="league")
    ap.add_argument("--config", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("roster")
    p = sub.add_parser("play")
    p.add_argument("--ours", required=True, help="comma list of our engine ids (side a)")
    p.add_argument("--vs", required=True, help="comma list of opponent ids (side b)")
    p.add_argument("--conditions", default="equal_nodes,equal_time")
    p.add_argument("--nodes", default=None, help="comma list of equal_nodes levels (default: league.toml)")
    p.add_argument("--tc", default=None, help="comma list of equal_time clocks at the reference speed")
    p.add_argument("--sets", default=None)
    p.add_argument("--seeds", default=None)
    p.add_argument("--pairs", type=int, default=20)
    p.add_argument("--concurrency", type=int, default=os.cpu_count() or 1)
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("standings")
    p.add_argument("--json", action="store_true")
    p.add_argument("--games-csv", default=None, help="also write game-level results here")
    p.add_argument("--seeds", default=None, help="only these seeds (e.g. a fresh replication)")
    p = sub.add_parser("diagnose")
    p.add_argument("runs", nargs="*", help="run dirs (default: every finished league run, filtered below)")
    p.add_argument("--ours", default=None)
    p.add_argument("--vs", default=None)
    p.add_argument("--condition", default=None)
    p.add_argument("--out", required=True)
    p.add_argument("--judge", default="sf_18:nodes=50000")
    p.add_argument("--verify", default="sf_17.1:nodes=50000")
    p.add_argument("--deeper", type=float, default=4.0)
    p.add_argument("--syzygy", default=None)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--max-games", type=int, default=0)
    p.add_argument("--seeds", default=None, help="only league runs with these seeds")
    p.add_argument("--swap", action="store_true", help="study side b of the selected runs (its losses and probes)")
    p = sub.add_parser("ideas")
    p.add_argument("--diagnosis", required=True, help="JSON written by `diagnose`")
    p.add_argument("--out", required=True, help="records (JSONL)")
    p.add_argument("--deep", default="sf_18:nodes=1000000")
    p.add_argument("--confirm", default="sf_17.1:nodes=500000,ethereal14:nodes=1000000")
    p.add_argument("--syzygy", default=None)
    p.add_argument("--opponent-choices", type=int, default=3, help="opponent choices per game (0 = none)")
    p.add_argument("--max-games", type=int, default=0, help="only the first N diagnosed games (smoke runs)")
    p.add_argument("--workers", type=int, default=1)
    a = ap.parse_args(argv)

    from .roster import load
    roster = Roster(load(a.config) if a.config else None, verify=a.cmd != "roster")
    H = home()
    os.environ.setdefault("LEAGUE_HOME", H)

    if a.cmd == "roster":
        for eid, e in roster.entries.items():
            missing = ""
            try:
                eng = roster.engine(eid, "equal_nodes", 256, nps=1_000_000)
                if not os.path.isfile(eng.cmd):
                    missing = f"  MISSING {eng.cmd}"
                for k, v in eng.opts.items():
                    if isinstance(v, str) and v.startswith("/") and not os.path.exists(v):
                        missing += f"  MISSING {k}={v}"
            except Exception as ex:          # noqa: BLE001 - report, don't stop the listing
                missing = f"  NOT READY: {ex}"
            print(f"{eid:12s} {e.family:9s} {e.node_unit:13s} {'ours' if e.ours else '':4s} {e.note}{missing}")
        return

    if a.cmd == "play":
        lc = roster.cfg["league"]
        conds = _csv(a.conditions)
        bad = set(conds) - set(CONDITIONS)
        if bad:
            sys.exit(f"unknown condition {bad}")
        if {"equal_nodes", "equal_time"} - set(conds):
            print("NOTE: the league rule is both equal_nodes and equal_time; this run has only "
                  f"{conds}, so its results stay incomplete until the other condition is played.")
        levels = {"equal_nodes": [int(x) for x in _csv(a.nodes)] or roster.cfg["conditions"]["equal_nodes"]["levels"],
                  "equal_time": _csv(a.tc) or roster.cfg["conditions"]["equal_time"]["levels"]}
        pairings = [(x, y) for x in _csv(a.ours) for y in _csv(a.vs) if x != y]
        for x, y in pairings:
            for z in (x, y):
                if z not in roster.entries:
                    sys.exit(f"{z} is not in the roster")
        todo = schedule.plan(roster, pairings, conds, levels, _csv(a.sets) or lc["sets"],
                             [int(s) for s in _csv(a.seeds)] or lc["seeds"], a.pairs)
        schedule.execute(roster, todo, a.concurrency, dry_run=a.dry_run)
        return

    rows = schedule.read_index(H)
    if a.cmd == "standings":
        if a.seeds:
            rows = [r for r in rows if r["seed"] in [int(x) for x in _csv(a.seeds)]]
        if a.games_csv:
            with open(a.games_csv, "w") as f:
                f.write(standings.games_csv(rows))
        if a.json:
            P = standings.pool(rows)
            print(json.dumps({"|".join(k): v for k, v in P.items()}, indent=1))
        else:
            print(standings.table(rows))
        return

    if a.cmd == "ideas":
        from . import ideas
        confirm = []
        for item in _csv(a.confirm):
            eid, _, lim = item.partition(":")
            k, _, v = lim.partition("=")
            if eid in roster.entries and not roster.entries[eid].stockfish:
                eng = roster.engine(eid, "equal_nodes", int(v), nps=1_000_000)
                confirm.append(UciSpec(eid, eng.cmd, eng.args, (("Hash", 16), ("Threads", 1)), ((k, int(v)),),
                                       eng.env))
            else:
                confirm.append(_spec(item, eid, roster.sf))
        E = ideas.Engines(_spec(a.deep, "deep", roster.sf), tuple(confirm), a.syzygy)
        tasks = ideas.tasks_from_diagnosis(a.diagnosis, H, E, opp_choices=a.opponent_choices,
                                           max_games=a.max_games)
        print(f"{len(tasks)} positions to analyse")
        print(json.dumps(ideas.build(tasks, a.out, workers=a.workers), indent=1))
        return

    if a.cmd == "diagnose":
        runs = a.runs or [r["run"] for r in rows if not r.get("skipped")
                          and (not a.ours or r["a"] in _csv(a.ours)) and (not a.vs or r["b"] in _csv(a.vs))
                          and (not a.condition or r["condition"] == a.condition)
                          and (not a.seeds or r["seed"] in [int(x) for x in _csv(a.seeds)])]
        judge = _spec(a.judge, "judge", roster.sf)
        verify = _spec(a.verify, "verify", roster.sf)
        s = diagnose.run(runs, a.out, judge, verify, workers=a.workers, max_games=a.max_games, deeper=a.deeper,
                         syzygy=a.syzygy, args=vars(a), swap=a.swap)
        print(json.dumps(s, indent=1))
        print(f"report: {os.path.splitext(a.out)[0]}.md")


if __name__ == "__main__":
    main()
