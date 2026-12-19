"""observatory CLI.

  python -m observatory check     [--registry DIR]              validate the registry
  python -m observatory report    [--registry DIR] [--out DIR]  report.json, report.md, index.html
  python -m observatory import chesslab-site   FILE  [--commit SHA]
  python -m observatory import chesslab-report FILE  [--commit SHA]
  python -m observatory import chesslab-labdb  LABDIR [--freeze FILE] [--commit SHA]
  python -m observatory plan      --half-width ELO [--sd 0.27] [--at ELO]   pairs needed
  python -m observatory freeze    PLAN.json                     freeze a plan's protocol into prereg/

Importers only read their sources (SQLite is opened read-only and snapshotted).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys

from . import ingest, records, report, site, stats

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REG = os.path.join(HERE, "registry")
DEFAULT_OUT = os.path.join(HERE, "out")


def _write_import(reg_dir, name, models, obs):
    mpath = os.path.join(reg_dir, "models.json")
    existing = json.load(open(mpath)) if os.path.exists(mpath) else []
    merged = ingest.merge_models(existing, models)
    with open(mpath, "w") as f:
        json.dump(merged, f, indent=1, ensure_ascii=False)
        f.write("\n")
    records.write_jsonl(os.path.join(reg_dir, "observations", f"{name}.jsonl"), obs)
    records.load(reg_dir)   # refuse to leave an invalid registry behind
    print(f"{name}: {len(models)} model cards, {len(obs)} observations")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="observatory")
    ap.add_argument("--registry", default=DEFAULT_REG)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    r = sub.add_parser("report")
    r.add_argument("--out", default=DEFAULT_OUT)
    i = sub.add_parser("import")
    i.add_argument("kind", choices=["chesslab-site", "chesslab-report", "chesslab-labdb"])
    i.add_argument("source")
    i.add_argument("--commit")
    i.add_argument("--freeze")
    i.add_argument("--name", help="observation file name (default: the importer's)")
    p = sub.add_parser("plan")
    p.add_argument("--half-width", type=float, required=True)
    p.add_argument("--sd", type=float, default=0.27)
    p.add_argument("--at", type=float, default=0.0)
    fz = sub.add_parser("freeze")
    fz.add_argument("plan")
    a = ap.parse_args(argv)

    if a.cmd == "check":
        reg = records.load(a.registry)
        print(f"ok: {len(reg.models)} models, {len(reg.observations)} observations "
              f"({len(reg.active_observations())} active), {len(reg.preregs)} preregistrations, {len(reg.plans)} plans")
    elif a.cmd == "report":
        reg = records.load(a.registry)
        rep = report.build(reg)
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "report.json"), "w") as f:
            json.dump(rep, f, indent=1, ensure_ascii=False)
        with open(os.path.join(a.out, "report.md"), "w") as f:
            f.write(report.markdown(rep))
        with open(os.path.join(a.out, "index.html"), "w") as f:
            f.write(site.render(rep))
        print(f"wrote {a.out}/report.json, report.md, index.html")
    elif a.cmd == "import":
        if a.kind == "chesslab-site":
            m, o = ingest.chesslab_site(a.source, a.commit)
            name = "e1-site"
        elif a.kind == "chesslab-report":
            m, o = ingest.chesslab_confirm_report(a.source, a.commit)
            name = "e1-confirm"
        else:
            m, o = ingest.chesslab_labdb(a.source, a.freeze, a.commit)
            name = "e1-lab"
        _write_import(a.registry, a.name or name, m, o)
    elif a.cmd == "plan":
        n = stats.pairs_needed(a.half_width, a.sd, at_elo=a.at)
        print(f"{n} pairs ({2 * n} games) for a 95% interval of ±{a.half_width:g} Elo at {a.at:+g} "
              f"(pair-score sd {a.sd})")
    elif a.cmd == "freeze":
        plan = json.load(open(a.plan))
        proto = plan.get("protocol")
        if not proto:
            sys.exit("plan has no 'protocol' block to freeze")
        out = os.path.join(a.registry, "prereg", f"{proto['id']}.json")
        if os.path.exists(out):
            sys.exit(f"{out} already exists: a frozen protocol is never overwritten")
        proto = dict(proto)
        proto["frozen_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            proto["frozen_commit"] = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"],
                                                             cwd=a.registry, text=True).strip()
        except Exception:
            pass
        proto["from_plan"] = os.path.relpath(a.plan, a.registry)
        with open(out, "w") as f:
            json.dump(proto, f, indent=1)
            f.write("\n")
        print(f"frozen {out} at {proto['frozen_at']}; commit it before any {proto.get('stage', 'confirmation')} result exists")


if __name__ == "__main__":
    main()
