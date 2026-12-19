# Model Strength Observatory

Turns every finished experiment into one picture of what makes a model strong:
a strength-versus-size frontier, an offline statistical audit of every
preregistered claim, and a registry of planned experiments. It runs on any
machine with Python 3.10+, needs no GPU and no network, and imports nothing
outside the standard library.

**It only reads.** Importers take finished result files, or copies of them. A
lab database is opened read-only and snapshotted into memory before it is read,
so a running lab is never locked or modified. Nothing here writes into a lab's
configurations, checkpoints or output directories.

```bash
cd observatory
python3 -m observatory check                  # validate the registry
python3 -m observatory report                 # out/report.json, out/report.md, out/index.html
python3 -m pytest -q tests                    # 24 tests
```

`out/index.html` is one self-contained page (no server, works on a phone, light
and dark). `out/report.md` is the same content for review in a pull request.

## What it shows

**Strength frontier.** Each model's best evidence against its own original:
final seeds > confirmation seeds > screening. Elo with 95% intervals over
colour-reversed pairs (pentanomial; the same numbers as fastchess and the chess
lab's `e1/site.combine`, checked in the tests). Per model: size, parameter
count, compression method and allocation, training history, seeds, opponent and
match conditions.

**Three measures, never combined.** Equal nodes (evaluation quality), equal time
(practical strength) and equal memory (deployment efficiency) each get their own
section; a result is never pooled or ranked across them. An observation's
measure comes from its conditions (`tc` = equal time, `memory` = equal memory,
otherwise equal nodes, or an explicit `measure`).

**The frontier is a Pareto classification only.** It never claims that a model
is as strong as the original; only a preregistered non-inferiority or
equivalence claim does that.

| | |
|---|---|
| Pareto-optimal | nothing no larger is stronger, even on the point estimate |
| tied | something no larger is stronger, but not significantly |
| dominated | something no larger is significantly stronger (difference > 1.96 × combined se) |

Filled points come from fresh seeds, hollow ones from screening only. A
screening result is never shown as a verdict.

**Claim verdicts** (per preregistered claim, shown beside the model it is about):

| Verdict | Meaning |
|---|---|
| superiority | stronger, by the protocol's own rule (for a comparison: the winner) |
| non-inferiority | not measurably weaker within the stated margin. Not equivalence |
| inconclusive | the rule was not met and the opposite was not shown either. For a superiority claim this reads "not demonstrated", which is not evidence of no effect |
| failed | the claimed effect is ruled out (e.g. weaker by more than the margin) |
| pending | results not in yet |

(`equivalence` exists only for a protocol that asks for two one-sided tests.)

## The statistical audit

For each protocol in `registry/prereg/` the report checks:

| Check | What it does |
|---|---|
| Seed separation | screening, confirmation and final seed sets are disjoint; no claim model has a screening result on a reserved seed, a confirmation result outside the confirmation seeds, or any result on final seeds before the final stage |
| Preregistration | the protocol has a freeze time earlier than its first result; otherwise it is flagged post hoc |
| Completeness | every model a claim needs has results on every seed of the stage (or of the current look) |
| Threshold | each claim's own frozen rule decides the verdict (below) |
| Per-seed consistency | the seeds agree on the sign and, by Cochran's Q, on the size |
| Paired comparison | when opening-level pair scores are imported, the opening-paired difference is reported beside the frozen rule (tighter when both candidates met the same openings) |
| Multiple comparisons | Holm within each declared family of a protocol (a claim's `family`; default `primary`, or `secondary` for reported-only checks), never across protocols; Benjamini-Hochberg shown for reference. It decides a verdict only for the primary family of a protocol that names it, otherwise it is reported |

Claim kinds:

| Kind | Confirmed when | Failed when |
|---|---|---|
| `difference` (E1's rule) | \|Elo(b) − Elo(a)\| > z × combined se AND the same sign on every seed | the claimed direction is ruled out |
| `superiority` | lower bound (z, default 1.96; 2.178 for a two-look Pocock design) > threshold AND every seed above it | upper bound < threshold |
| `equivalence` | the 90% interval lies inside ±margin (two one-sided tests at 5%) | the interval lies entirely outside the margin |
| `non_inferiority` | the lower end > −margin (90% interval by default; a protocol can set its own z and require every seed above −margin, as the ladder does) | the interval lies below −margin |

A claim can name its own opponent (`reference`), as the distillation match's shared-opponent check does. A claim can name a model by id, or by a selector such as
`{"select": {"compression.allocation": "evo-sensitivity", "compression.budget_bytes": 750000}}`,
so a protocol frozen before the finalists were known can still name "the
finalist of X". A selector that matches two models with results fails the claim
as ambiguous.

## Registry

| Path | What |
|---|---|
| `registry/models.json` | model cards: size, size kind, parameters, layout, compression method and allocation, training history, teacher, speed, provenance |
| `registry/observations/*.jsonl` | one match result per line: model, reference, stage, seed, pentanomial counts from the candidate's side, conditions, source commit |
| `registry/prereg/*.json` | frozen protocols (claims, seeds, looks, correction) |
| `registry/distill/*.json` | planned experiments: `distill-v1` (the distillation match and its N1a decision) and `n1a` (wider students, GPU) |

What is in it today:

- **E1 screening matches** (22), imported from the chess lab's
  `experiments/chesslab/site/results.json` at commit `c53ab4e` with
  `import chesslab-site`.
- **E1 confirmation primaries** (8 finalists), as summary figures copied from
  the E1 thread's report. They carry no pentanomial counts, so the audit marks
  them as summaries. They are replaced automatically when the lab's
  `results/e1-confirm.json` (from `e1/confirm_report.py`) or a copy of its
  `lab.db` is imported.
- **The chess lab's frozen protocols**, mirrored (the lab's files are
  authoritative): E1 confirmation (`prereg/e1-confirm.json`, from
  `results/e1-confirm-freeze.json`, commit `cda7e4b`), the 1.75–2.9 MB budget
  ladder (`prereg/e1-ladder.json`) and the distillation match
  (`prereg/e1-distill.json`), both from `results/e1-ladder-plan.json`
  (commit `6fb4be6`, amended `603deb9`).
- **The distillation registry**: the original small net, the
  big-net-distilled small net D1, the equal-budget match, what result would
  justify N1a, and the N1a width ladder with its GPU requirements. See
  [`registry/distill/README.md`](registry/distill/README.md).

## Findings

`registry/findings/*.json` holds conclusions a person has accepted (methodological, negative, positive,
descriptive), with who decided and when. A finding can carry a check (`rank_stability`, `estimates`,
`noninferiority`) whose numbers the report recomputes from the registry every time; if the evidence no
longer matches what was recorded, the finding is shown as "evidence changed" instead of staying silently stale.

## Importers

```bash
python3 -m observatory import chesslab-site   path/to/site/results.json --commit SHA
python3 -m observatory import chesslab-report path/to/results/e1-confirm.json --commit SHA
python3 -m observatory import chesslab-labdb  path/to/lab-dir --freeze path/to/e1-confirm-freeze.json --commit SHA
```

Every importer checks the orientation of each record's pentanomial counts
against the Elo the lab itself reported for it, and refuses the record if
neither orientation reproduces it. Model cards that already exist keep every
field they have (hand edits win over imports).

## Planning and freezing

```bash
python3 -m observatory plan --half-width 12        # pairs for a ±12 Elo interval (pair sd 0.27 from E1)
python3 -m observatory freeze registry/distill/distill-v1.json
```

`freeze` copies a plan's `protocol` block into `registry/prereg/` with the time
and commit, and never overwrites a frozen protocol. Commit it before the first
result of its stage exists.

## Not built yet

- Importer for Challenger Lab match records (`result.json` + `pairs.jsonl`),
  which would give opening-paired comparisons and opponent populations.
- Importer for the poker lab's paired deals (the statistics already take any
  paired block scores).
- The pentanomial helpers here duplicate the Challenger Lab's `stats.py` and
  the chess lab's `combine`; they should move into evolution-core as a lab
  estimator once both are merged.
