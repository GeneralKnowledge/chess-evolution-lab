"""The league roster: who plays, how each engine is started, and its budget under each
condition. Engines become challenger `Engine` objects, so every match uses the Challenger
Lab's match runner and writes the same records (manifest, PGN, pairs, result)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, replace

from challenger import config as ch_config
from challenger.competitions import machine_nps
from challenger.engines import Engine, Stockfish, load_candidates, sha256_file

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG = os.path.join(HERE, "league.toml")
CONDITIONS = ("equal_nodes", "equal_time", "native")
AB_UNITS = ("stockfish-ab", "ab")


def home() -> str:
    return os.path.abspath(os.environ.get("LEAGUE_HOME", os.path.expanduser("~/league-work")))


def load(path: str | None = None) -> dict:
    with open(path or DEFAULT_CONFIG, "rb") as f:
        return tomllib.load(f)


def _expand(x: str) -> str:
    os.environ.setdefault("LEAGUE_HOME", home())
    os.environ.setdefault("CHALLENGER_HOME", ch_config.home())
    y = os.path.expanduser(os.path.expandvars(x))
    if "$" in y:
        raise ValueError(f"{x!r} names an environment variable that is not set")
    return y


@dataclass
class Entry:
    id: str
    family: str
    note: str = ""
    ours: bool = False
    generation: int | None = None
    stockfish: str | None = None         # pinned official version (challenger lab.toml)
    candidate: str | None = None         # name in the candidates file
    cmd: str | None = None
    options: dict = field(default_factory=dict)
    env: dict = field(default_factory=dict)
    node_unit: str = "unknown"
    native: dict | None = None
    max_nodes: int | None = None
    max_tc_s: float | None = None
    bench: int | None = None
    source: dict | None = None
    hardware_note: str | None = None
    overhead_option: str = "Move Overhead"     # UCI option that sets the move overhead (ms)

    @property
    def unit_class(self) -> str:
        return "ab" if self.node_unit in AB_UNITS else self.node_unit


def entries(cfg: dict) -> dict[str, Entry]:
    out = {}
    for k, v in cfg["engines"].items():
        known = {f for f in Entry.__dataclass_fields__ if f != "id"}
        bad = set(v) - known
        if bad:
            raise ValueError(f"engine {k}: unknown keys {sorted(bad)}")
        e = Entry(id=k, **v)
        if e.stockfish:
            e.node_unit = "stockfish-ab"
        if sum(x is not None for x in (e.stockfish, e.candidate, e.cmd)) != 1:
            raise ValueError(f"engine {k}: give exactly one of stockfish, candidate, cmd")
        out[k] = e
    return out


def tc_seconds(tc: str) -> float:
    base, _, inc = tc.split("/")[-1].partition("+")
    return float(base) + 40 * float(inc or 0)


def scale_tc(tc: str, nps: int, reference_nps: int) -> str:
    """A clock defined at the reference speed, rescaled for this machine (slower machine
    -> more seconds, so the same amount of Stockfish-18 search fits in it)."""
    base, _, inc = tc.partition("+")
    f = reference_nps / nps
    return f"{float(base) * f:.3g}+{float(inc or 0) * f:.3g}"


def condition_tag(condition: str, level) -> str:
    if condition == "equal_nodes":
        return f"n{level}"
    if condition == "equal_time":
        return f"tc{level}"
    return "native"


def runnable(e: Entry, condition: str, level) -> str | None:
    """None if e can play at this level, otherwise why not (reported, never dropped silently)."""
    if condition == "native":
        return None if e.native else "no native limit declared"
    if condition == "equal_nodes" and e.max_nodes is not None and int(level) > e.max_nodes:
        return f"cost: {level} nodes > max_nodes {e.max_nodes} on this hardware"
    if condition == "equal_time" and e.max_tc_s is not None and tc_seconds(str(level)) > e.max_tc_s:
        return f"cost: clock {level} > max_tc_s {e.max_tc_s}"
    return None


class Roster:
    def __init__(self, cfg: dict | None = None, ch_cfg: dict | None = None, verify: bool = True):
        os.environ.setdefault("LEAGUE_HOME", home())
        os.environ.setdefault("CHALLENGER_HOME", ch_config.home())
        self.cfg = cfg or load()
        self.ch_cfg = ch_cfg or ch_config.load()
        self.entries = entries(self.cfg)
        self.sf = Stockfish(self.ch_cfg, ch_config.home())
        self.verify = verify
        self._cands = None
        for e in self.entries.values():
            if e.candidate:
                try:
                    e.node_unit = self.candidates()[e.candidate].node_unit
                except (ValueError, KeyError, OSError):
                    pass                     # environment not set yet: `roster` reports it

    def candidates(self):
        if self._cands is None:
            ps = self.cfg["league"]["candidates"]
            self._cands = {}
            for p in ([ps] if isinstance(ps, str) else ps):
                if not os.path.isabs(p):
                    p = os.path.join(HERE, p)
                self._cands.update(load_candidates(p))
        return self._cands

    def limit(self, e: Entry, condition: str, level, nps: int | None = None) -> dict:
        if condition == "equal_nodes":
            return {"nodes": int(level)}
        if condition == "equal_time":
            ref = self.cfg["conditions"]["equal_time"].get("reference_nps", 1_000_000)
            nps = nps or machine_nps(self.sf, ch_config.home())
            return {"tc": scale_tc(str(level), nps, ref)}
        if condition == "native":
            return dict(e.native)
        raise ValueError(condition)

    def engine(self, eid: str, condition: str, level=None, nps: int | None = None) -> Engine:
        e = self.entries[eid]
        lim = self.limit(e, condition, level, nps)
        name = f"{eid}@{condition_tag(condition, level)}"
        if e.stockfish:
            base = {"Threads": 1, "Hash": 16, **e.options}
            eng = self.sf.engine(name, e.stockfish, lim, base, tier=e.family, verify=self.verify)
        elif e.candidate:
            c = self.candidates()[e.candidate]
            eng = c.engine(lim).renamed(name)
        else:
            cmd = _expand(e.cmd)
            opts = {k: (_expand(v) if isinstance(v, str) and "$" in v else v) for k, v in e.options.items()}
            env = {k: _expand(str(v)) for k, v in e.env.items()}
            files = tuple(sorted((k, sha256_file(v)) for k, v in opts.items() if isinstance(v, str) and os.path.isfile(v)))
            eng = Engine(name=name, cmd=cmd, options=tuple(sorted(opts.items())), limit=tuple(sorted(lim.items())),
                         version=(e.source or {}).get("tag"), sha256=sha256_file(cmd) if os.path.isfile(cmd) else None,
                         node_unit=e.node_unit, tier=e.family, env=tuple(sorted(env.items())), files=files)
        if condition == "equal_time" and "move_overhead_ms" in self.cfg["conditions"]["equal_time"]:
            eng = eng.with_options(**{e.overhead_option: int(self.cfg["conditions"]["equal_time"]["move_overhead_ms"])})
        return replace(eng, tier=e.family)

    def describe(self, eid: str) -> dict:
        e = self.entries[eid]
        return {"id": e.id, "family": e.family, "ours": e.ours, "generation": e.generation, "node_unit": e.node_unit,
                "unit_class": e.unit_class, "note": e.note, "source": e.source, "hardware_note": e.hardware_note,
                "stockfish": e.stockfish, "candidate": e.candidate}
