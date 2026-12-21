"""Opening pools: several independent books, split by role with no leakage.

Every opening is reduced to a start position (FEN). Its key is the first four FEN
fields (board, side to move, castling, en passant), and its role comes from a salted
hash of that key, so the same position gets the same role whichever book it is in,
and the split does not depend on file order. Pools for protected roles are only
handed out through an evolution_core grant (see `protected`).
"""

from __future__ import annotations

import hashlib
import json
import os
import random

from evolution_core.experiments.heldout import AUDITED, ROLES, AccessLog, Grant, HeldoutAccessError, SeedPlan

ROLE_ORDER = ("search", "dev", "dev_heldout", "final")


def key(fen: str) -> str:
    return " ".join(fen.split()[:4])


def opening_id(fen: str) -> str:
    return hashlib.sha256(key(fen).encode()).hexdigest()[:12]


def role_of(fen: str, salt: str, split: dict) -> str:
    h = int.from_bytes(hashlib.sha256(f"{salt}|{key(fen)}".encode()).digest()[:8], "big") / 2 ** 64
    acc = 0.0
    for r in ROLE_ORDER:
        acc += split.get(r, 0.0)
        if h < acc:
            return r
    return ROLE_ORDER[-1]


def read_epd(path: str) -> list[str]:
    out = []
    with open(path) as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 4:
                # EPD has 4 fields (+ opcodes); give fastchess a full FEN
                out.append(" ".join(parts[:4]) + " 0 1")
    return out


def pgn_to_fens(path: str) -> list[str]:
    import chess.pgn
    out = []
    with open(path) as f:
        while (g := chess.pgn.read_game(f)) is not None:
            b = g.end().board()
            out.append(" ".join(b.fen().split()[:4]) + " 0 1")
    return out


def build(cfg: dict, book_dir: str, out_dir: str) -> dict:
    """Write <out_dir>/<set>/<role>.epd and manifest.json; returns the manifest."""
    oc = cfg["openings"]
    salt, split = oc["salt"], oc["split"]
    if abs(sum(split.values()) - 1.0) > 1e-9 or set(split) - set(ROLES):
        raise ValueError(f"bad split {split}")
    man = {"salt": salt, "split": split, "sets": {}}
    for name, s in oc["sets"].items():
        src = os.path.join(book_dir, s["file"])
        fens = pgn_to_fens(src) if src.endswith(".pgn") else read_epd(src)
        seen, pools = set(), {r: [] for r in ROLE_ORDER}
        for fen in fens:
            k = key(fen)
            if k in seen:
                continue
            seen.add(k)
            pools[role_of(fen, salt, split)].append(fen)
        os.makedirs(os.path.join(out_dir, name), exist_ok=True)
        roles = {}
        for r, lst in pools.items():
            p = os.path.join(out_dir, name, f"{r}.epd")
            body = "".join(f + "\n" for f in lst)
            with open(p, "w") as f:
                f.write(body)
            roles[r] = {"count": len(lst), "sha256": hashlib.sha256(body.encode()).hexdigest()}
        man["sets"][name] = {"source": s["file"], "source_sha256": s.get("sha256"), "unique": len(seen), "roles": roles}
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1, sort_keys=True)
    return man


class Pools:
    """Read access to built pools. `search` and `dev` are open; `dev_heldout` and
    `final` need a grant (checked and audited by evolution_core)."""

    def __init__(self, out_dir: str, seedplan: SeedPlan, log: AccessLog | None):
        self.dir = out_dir
        self.man = json.load(open(os.path.join(out_dir, "manifest.json")))
        self.plan = seedplan
        self.log = log
        self._granted: dict = {}     # (role, candidate, evaluator, purpose) -> seeds; one audited use per run

    def sets(self) -> list[str]:
        return sorted(self.man["sets"])

    def _read(self, oset: str, role: str) -> list[str]:
        p = os.path.join(self.dir, oset, f"{role}.epd")
        body = open(p).read()
        want = self.man["sets"][oset]["roles"][role]["sha256"]
        if hashlib.sha256(body.encode()).hexdigest() != want:
            raise HeldoutAccessError(f"{p} changed since the pools were built")
        return body.splitlines()

    def sample(self, oset: str, role: str, n: int, seed: int, grant: Grant | None = None,
               candidate: str | None = None) -> list[str]:
        """n distinct openings from one pool, chosen by `seed` (which must belong to `role`).
        Same (set, role, n, seed) -> same openings in the same order.

        Protected roles are opened once per Pools object (= one evaluation run) and
        candidate: the first call is checked and audited, later calls in the same run
        (other sets, other opponents) reuse that grant. A new run is a new use."""
        if role in AUDITED or role == "final":
            if grant is None:
                raise HeldoutAccessError(f"{role} openings need a grant")
            k = (role, candidate, grant.evaluator, grant.purpose)
            if k not in self._granted:
                self._granted[k] = self.plan.seeds(role, grant, self.log, candidate)
            allowed = self._granted[k]
            if seed not in allowed:
                raise HeldoutAccessError(f"seed {seed} is not a {role} seed")
        else:
            self.plan.check(role, [seed])
        pool = self._read(oset, role)
        if n > len(pool):
            raise ValueError(f"{oset}/{role} has only {len(pool)} openings")
        rng = random.Random(f"{oset}|{role}|{seed}")
        return rng.sample(pool, n)


def write_epd(fens: list[str], path: str) -> str:
    with open(path, "w") as f:
        f.writelines(x + "\n" for x in fens)
    return path
