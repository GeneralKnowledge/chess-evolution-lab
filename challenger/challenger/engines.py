"""Engines: pinned Stockfish opponents and the candidates we challenge them with.

An engine is a UCI command plus options plus a search limit. Stockfish binaries are
verified by sha256 and `bench` signature before use; candidates declare what their
"node" means so that equal-compute matches never compare incomparable units.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tomllib
from dataclasses import dataclass, field, replace

LIMIT_KEYS = ("nodes", "depth", "movetime", "tc")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


@dataclass(frozen=True)
class Engine:
    name: str
    cmd: str
    args: tuple = ()
    options: tuple = ()              # ((name, value), ...) sorted, hashable
    limit: tuple = ()                # ((key, value), ...) one of LIMIT_KEYS (+ optional extras)
    version: str | None = None
    sha256: str | None = None
    node_unit: str = "unknown"       # "stockfish-ab" for alpha-beta nodes comparable to Stockfish's
    tier: str | None = None
    flags: tuple = ()                # e.g. ("uci_elo",) for weakened rungs that are not reproducible
    env: tuple = ()                  # ((name, value), ...) environment variables set for the engine process
    files: tuple = ()                # ((option, sha256), ...) of files named in options (nets)

    @property
    def opts(self) -> dict:
        return dict(self.options)

    @property
    def lim(self) -> dict:
        return dict(self.limit)

    def launcher(self, dirpath: str) -> "Engine":
        """fastchess cannot set per-engine environment variables: an engine with `env`
        is started through a small wrapper script written into the run directory."""
        if not self.env:
            return self
        import shlex
        import stat
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in self.name)
        path = os.path.join(dirpath, f"engine-{safe}.sh")
        body = "#!/bin/sh\n" + "".join(f"export {k}={shlex.quote(str(v))}\n" for k, v in self.env) + \
            f"exec {shlex.quote(self.cmd)} \"$@\"\n"
        with open(path, "w") as f:
            f.write(body)
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return replace(self, cmd=path)

    def with_options(self, **kw) -> "Engine":
        o = self.opts
        o.update(kw)
        return replace(self, options=tuple(sorted(o.items())))

    def with_limit(self, **kw) -> "Engine":
        return replace(self, limit=tuple(sorted(kw.items())))

    def renamed(self, name: str) -> "Engine":
        return replace(self, name=name)

    def fastchess_args(self) -> list[str]:
        """`-engine ...` arguments for fastchess, limit included (per engine)."""
        out = ["-engine", f"cmd={self.cmd}", f"name={self.name}"]
        if self.args:
            out.append("args=" + " ".join(self.args))
        lim = self.lim
        if not lim:
            raise ValueError(f"engine {self.name} has no search limit")
        if "tc" in lim:
            out.append(f"tc={lim['tc']}")
        else:
            out.append("tc=inf")
        if "nodes" in lim:
            out.append(f"nodes={int(lim['nodes'])}")
        if "depth" in lim:
            out.append(f"depth={int(lim['depth'])}")
        if "movetime" in lim:
            out.append(f"st={lim['movetime'] / 1000:g}")
        for k, v in self.options:
            if isinstance(v, bool):
                v = "true" if v else "false"
            out.append(f"option.{k}={v}")
        return out

    def describe(self) -> dict:
        return {"name": self.name, "cmd": self.cmd, "args": list(self.args), "options": self.opts,
                "limit": self.lim, "version": self.version, "sha256": self.sha256,
                "node_unit": self.node_unit, "tier": self.tier, "flags": list(self.flags),
                "env": dict(self.env), "files": dict(self.files)}


def _limit(d: dict) -> tuple:
    keys = [k for k in d if k in LIMIT_KEYS]
    if len(keys) != 1:
        raise ValueError(f"limit needs exactly one of {LIMIT_KEYS}, got {d}")
    return tuple(sorted(d.items()))


class Stockfish:
    """Pinned official Stockfish binaries under <home>/stockfish/<version>/stockfish."""

    def __init__(self, cfg: dict, home: str):
        self.cfg = cfg["stockfish"]
        self.home = home
        self._verified: set[str] = set()

    def path(self, version: str) -> str:
        if version not in self.cfg["versions"]:
            raise KeyError(f"Stockfish {version} is not pinned in lab.toml")
        return os.path.join(self.home, "stockfish", version, "stockfish")

    def verify(self, version: str, bench: bool = True) -> str:
        """Refuse a binary whose sha256 or bench signature differs from the pin."""
        p = self.path(version)
        if version in self._verified:
            return p
        pin = self.cfg["versions"][version]
        if not os.path.exists(p):
            raise FileNotFoundError(f"{p} missing: run challenger/setup.sh")
        h = sha256_file(p)
        if h != pin["sha256"]:
            raise RuntimeError(f"{version}: sha256 {h} != pinned {pin['sha256']}")
        if bench:
            n = bench_nodes(p)
            if n != pin["bench"]:
                raise RuntimeError(f"{version}: bench {n} != pinned {pin['bench']}")
        self._verified.add(version)
        return p

    def engine(self, name: str, version: str, limit: dict, options: dict | None = None, tier=None,
               base: dict | None = None, verify: bool = True) -> Engine:
        p = self.verify(version) if verify else self.path(version)
        o = dict(base or {})
        o.update(options or {})
        flags = ("uci_elo",) if o.get("UCI_LimitStrength") else ()
        return Engine(name=name, cmd=p, options=tuple(sorted(o.items())), limit=_limit(limit), version=version,
                      sha256=self.cfg["versions"][version]["sha256"], node_unit="stockfish-ab", tier=tier,
                      flags=flags)


def bench_nodes(path: str) -> int:
    out = subprocess.run([path, "bench"], capture_output=True, text=True, timeout=600)
    m = re.search(r"Nodes searched\s*:\s*(\d+)", out.stdout + out.stderr)
    if not m:
        raise RuntimeError(f"{path}: no bench output")
    return int(m.group(1))


def bench_nps(path: str) -> int:
    out = subprocess.run([path, "bench"], capture_output=True, text=True, timeout=600)
    m = re.search(r"Nodes/second\s*:\s*(\d+)", out.stdout + out.stderr)
    if not m:
        raise RuntimeError(f"{path}: no bench output")
    return int(m.group(1))


@dataclass
class Candidate:
    """One of our engines, from a candidates TOML file:

        [candidates.champion]
        cmd = "/path/to/engine"
        args = []
        options = { Threads = 1, Hash = 16 }
        node_unit = "stockfish-ab"     # or "nn-playout", "mcts-visit", ...
        strongest = { Threads = 4, Hash = 256 }   # competition C
    """

    name: str
    cmd: str
    args: tuple = ()
    options: dict = field(default_factory=dict)
    node_unit: str = "unknown"
    strongest: dict = field(default_factory=dict)
    standin: bool = False            # a placeholder (e.g. an old Stockfish), never evidence about our engines
    env: dict = field(default_factory=dict)
    note: str = ""

    def engine(self, limit: dict, options: dict | None = None) -> Engine:
        o = dict(self.options)
        o.update(options or {})
        sha = sha256_file(self.cmd) if os.path.isfile(self.cmd) else None
        files = tuple(sorted((k, sha256_file(v)) for k, v in o.items() if isinstance(v, str) and os.path.isfile(v)))
        return Engine(name=self.name, cmd=self.cmd, args=tuple(self.args), options=tuple(sorted(o.items())),
                      limit=_limit(limit), sha256=sha, node_unit=self.node_unit,
                      flags=("standin",) if self.standin else (), env=tuple(sorted(self.env.items())), files=files)


def load_candidates(path: str) -> dict[str, Candidate]:
    with open(path, "rb") as f:
        d = tomllib.load(f)
    base = os.path.dirname(os.path.abspath(path))
    out = {}
    def expand(x: str, what: str) -> str:
        y = os.path.expanduser(os.path.expandvars(x))
        if "$" in y:
            raise ValueError(f"{path}: {what} {x!r} names an environment variable that is not set")
        return y

    def resolve(x: str) -> str:
        x = expand(x, "path")
        if not os.path.isabs(x) and os.path.exists(os.path.join(base, x)):
            x = os.path.join(base, x)
        return x

    for name, c in d.get("candidates", {}).items():
        opts = {k: (resolve(v) if isinstance(v, str) and ("/" in v or "$" in v) else v)
                for k, v in c.get("options", {}).items()}
        env = {k: (expand(v, "env value") if isinstance(v, str) else str(v)) for k, v in c.get("env", {}).items()}
        out[name] = Candidate(name, resolve(c["cmd"]), tuple(resolve(x) for x in c.get("args", ())),
                              opts,
                              c.get("node_unit", "unknown"), dict(c.get("strongest", {})),
                              bool(c.get("standin", False)), env, c.get("note", ""))
    return out
