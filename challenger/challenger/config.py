"""Lab configuration (lab.toml) and work directory."""

from __future__ import annotations

import os
import tomllib

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG = os.path.join(HERE, "lab.toml")


def home() -> str:
    return os.path.abspath(os.environ.get("CHALLENGER_HOME", os.path.expanduser("~/challenger-work")))


def load(path: str | None = None) -> dict:
    with open(path or DEFAULT_CONFIG, "rb") as f:
        return tomllib.load(f)


def rung_table(cfg: dict) -> dict[str, dict]:
    """id -> rung/variant definition (rungs keep their ladder order)."""
    out = {}
    for kind in ("rungs", "variants"):
        for r in cfg["ladder"].get(kind, []):
            if r["id"] in out:
                raise ValueError(f"duplicate ladder id {r['id']}")
            out[r["id"]] = {**r, "kind": kind}
    return out


def opponent(cfg: dict, sf, rid: str, verify: bool = True):
    r = rung_table(cfg)[rid]
    return sf.engine(rid, r["version"], r["limit"], r.get("options"), r.get("tier"), cfg["ladder"].get("base"),
                     verify=verify)
