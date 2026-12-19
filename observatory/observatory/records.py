"""The observatory's records: models, observations and preregistrations.

Everything lives as plain JSON under a registry directory, so a record can be read,
diffed and reviewed without the tool:

    registry/models.json            list of model cards
    registry/observations/*.jsonl   one match result per line (imported or hand-entered)
    registry/prereg/*.json          preregistered claims (frozen before the data)
    registry/distill/*.json         planned experiments (not run)
    registry/findings/*.json        formal findings a person accepted, with recomputed checks

The observatory only ever READS experiment outputs. Importers copy what they need
into this registry; they never write into a lab's directories.
"""

from __future__ import annotations

import glob
import json
import os
from dataclasses import dataclass, field

from . import stats

STAGES = ("screening", "confirmation", "final", "exploratory")
EVIDENCE_RANK = {"exploratory": 0, "screening": 1, "confirmation": 2, "final": 3}


class RegistryError(ValueError):
    pass


@dataclass
class Model:
    id: str
    label: str = ""
    domain: str = "chess"
    family: str = ""
    size_bytes: int | None = None
    size_kind: str = ""            # what size_bytes measures, e.g. "packed+xz", "budget upper bound"
    size_exact: bool = True
    params: int | None = None
    arch: str = ""
    compression: dict = field(default_factory=dict)   # method, allocation, budget_bytes, genome
    training: dict = field(default_factory=dict)      # kind, teacher, data, steps, commit, history[]
    sha256: str | None = None
    provenance: str = ""
    notes: str = ""
    is_reference: bool = False
    speed: dict = field(default_factory=dict)         # e.g. bench_nps, peak_rss_mb (search-speed cost)

    @classmethod
    def from_dict(cls, d):
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        extra = set(d) - set(cls.__dataclass_fields__)
        if extra:
            raise RegistryError(f"model {d.get('id')}: unknown fields {sorted(extra)}")
        return cls(**known)


@dataclass
class Observation:
    id: str
    model: str
    reference: str
    stage: str
    seed: int | None = None
    seeds: list | None = None          # for pooled summaries covering several seeds
    ptnml: list | None = None          # candidate's side: index i = pair score i/4
    elo: float | None = None           # summary-only observations (no counts available)
    err: float | None = None
    per_seed_elo: dict | None = None   # summary-only: point estimate per seed (signs)
    pairs: dict | None = None          # optional {opening_key: pair score} for paired tests
    conditions: dict = field(default_factory=dict)
    opponents: list | None = None      # opponent population, when not a single reference
    source: dict = field(default_factory=dict)
    time: str | None = None
    superseded_by: str | list | None = None   # importer name(s) whose records replace this summary

    @classmethod
    def from_dict(cls, d):
        extra = set(d) - set(cls.__dataclass_fields__)
        if extra:
            raise RegistryError(f"observation {d.get('id')}: unknown fields {sorted(extra)}")
        return cls(**d)

    @property
    def summary_only(self) -> bool:
        return self.ptnml is None

    def all_seeds(self) -> list:
        if self.seeds:
            return list(self.seeds)
        return [self.seed] if self.seed is not None else []

    def estimate(self) -> stats.EloEstimate:
        if self.ptnml is not None:
            return stats.pentanomial(self.ptnml)
        return stats.from_summary(self.elo, self.err)

    def measure(self) -> str:
        """Which budget is held equal: nodes (evaluation quality), time (practical strength) or
        memory (deployment efficiency). Never pooled or ranked together."""
        c = self.conditions
        if c.get("measure"):
            return c["measure"]
        if c.get("tc"):
            return "equal time"
        if c.get("memory"):
            return "equal memory"
        return "equal nodes"

    def condition_key(self) -> str:
        c = self.conditions
        return self.measure() + "|" + "|".join(f"{k}={c[k]}" for k in sorted(c)
                                               if k in ("nodes", "book", "engine", "tc", "memory"))


@dataclass
class Registry:
    root: str
    models: dict
    observations: list
    preregs: dict
    plans: dict
    findings: dict = field(default_factory=dict)

    def model(self, mid: str) -> Model:
        if mid not in self.models:
            raise RegistryError(f"unknown model {mid}")
        return self.models[mid]

    def active_observations(self) -> list:
        """Observations, minus summaries that a full import has replaced."""
        imported = {o.source.get("importer") for o in self.observations}
        def gone(o):
            sb = o.superseded_by
            names = [sb] if isinstance(sb, str) else (sb or [])
            return any(n in imported for n in names)
        return [o for o in self.observations if not gone(o)]


def _read_jsonl(path):
    out = []
    with open(path) as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise RegistryError(f"{path}:{i}: {e}") from e
    return out


def load(root: str) -> Registry:
    with open(os.path.join(root, "models.json")) as f:
        raw_models = json.load(f)
    models = {}
    for d in raw_models:
        m = Model.from_dict(d)
        if m.id in models:
            raise RegistryError(f"duplicate model id {m.id}")
        models[m.id] = m
    obs, seen = [], set()
    for path in sorted(glob.glob(os.path.join(root, "observations", "*.jsonl"))):
        for d in _read_jsonl(path):
            o = Observation.from_dict(d)
            if o.id in seen:
                raise RegistryError(f"duplicate observation id {o.id} ({path})")
            seen.add(o.id)
            obs.append(o)
    preregs = {}
    for path in sorted(glob.glob(os.path.join(root, "prereg", "*.json"))):
        with open(path) as f:
            d = json.load(f)
        d["_path"] = os.path.relpath(path, root)
        preregs[d["id"]] = d
    plans = {}
    for path in sorted(glob.glob(os.path.join(root, "distill", "*.json"))):
        with open(path) as f:
            d = json.load(f)
        d["_path"] = os.path.relpath(path, root)
        plans[d["id"]] = d
    findings = {}
    for path in sorted(glob.glob(os.path.join(root, "findings", "*.json"))):
        with open(path) as f:
            d = json.load(f)
        for item in (d if isinstance(d, list) else [d]):
            if item["id"] in findings:
                raise RegistryError(f"duplicate finding id {item['id']} ({path})")
            item["_path"] = os.path.relpath(path, root)
            findings[item["id"]] = item
    reg = Registry(root, models, obs, preregs, plans, findings)
    validate(reg)
    return reg


def validate(reg: Registry) -> None:
    errs = []
    for o in reg.observations:
        if o.stage not in STAGES:
            errs.append(f"{o.id}: stage {o.stage!r} not in {STAGES}")
        for mid in (o.model, o.reference):
            if mid not in reg.models:
                errs.append(f"{o.id}: unknown model {mid}")
        if o.ptnml is None and (o.elo is None or o.err is None):
            errs.append(f"{o.id}: needs ptnml, or elo and err for a summary")
        if o.ptnml is not None and (len(o.ptnml) != 5 or min(o.ptnml) < 0):
            errs.append(f"{o.id}: ptnml must be 5 non-negative counts")
        if not o.all_seeds():
            errs.append(f"{o.id}: no seed recorded")
    for p in reg.preregs.values():
        for c in p.get("claims", []):
            for k in ("a", "b"):
                if isinstance(c.get(k), str) and c[k] not in reg.models:
                    errs.append(f"prereg {p['id']} claim {c.get('id')}: unknown model {c[k]}")
    from .findings import validate as validate_findings
    errs += validate_findings(reg)
    if errs:
        raise RegistryError("registry invalid:\n  " + "\n  ".join(errs))


def write_jsonl(path: str, rows: list) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps({k: v for k, v in r.items() if v is not None}, sort_keys=False) + "\n")
