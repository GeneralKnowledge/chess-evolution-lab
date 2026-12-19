# Model Strength Observatory report

Generated 2026-12-19T20:39:36Z from 34 models and 30 observations. Elo is each model against the reference named in the heading, ± the 95% interval (pentanomial pairs). Stage = the strongest evidence available: final > confirmation > screening. Screening estimates of selected winners are biased upwards (they were picked for scoring well); a screening result is never shown as a verdict. Equal nodes (evaluation quality), equal time (practical strength) and equal memory (deployment efficiency) are separate sections and are never combined into one score. The frontier column is a Pareto classification only: it is not a claim that a model is as strong as the original.

## Strength vs SF18 small net (original): equal nodes

| Model | Size | Method | Allocation | Evidence (seeds) | Elo | Pareto | Claim verdict |
|---|---|---|---|---|---|---|---|
| small K2 | 2.98 MB | post-training quantisation | uniform int8 g64 | screening only (1) | -2 ± 35 | tied (not significant) (by sf18-small/K1) | — |
| small K1 | 2.90 MB | post-training quantisation | uniform int16 | screening only (1) | -0 (no interval) | Pareto-optimal | — |
| small K3s | 1.83 MB | post-training quantisation | uniform int4 g16 | screening only (1) | -94 ± 39 | dominated (by sf18-small/U1) | — |
| small K3 | 1.53 MB | post-training quantisation | uniform int4 g64 | screening only (1) | -342 ± 67 | dominated (by sf18-small/U1) | — |
| evo-activity finalist @1.50 MB | 1.50 MB (≤) | evolved mixed precision | evo-activity | fresh seeds (confirmation) (100001, 100002) | -26 ± 19 † | Pareto-optimal | inconclusive: no difference demonstrated |
| evo-sensitivity finalist @1.50 MB | 1.50 MB (≤) | evolved mixed precision | evo-sensitivity | fresh seeds (confirmation) (100001, 100002) | -35 ± 19 † | tied (not significant) (by e1c/evo-activity@1.50MB) | inconclusive: no difference demonstrated |
| small U1 | 1.36 MB | post-training quantisation | usage-tiered 95% int8, 5% int4, 0% ternary | screening only (1) | -36 ± 19 | tied (not significant) (by e1c/evo-sensitivity@1.25MB) | — |
| evo-activity finalist @1.25 MB | 1.25 MB (≤) | evolved mixed precision | evo-activity | fresh seeds (confirmation) (100001, 100002) | -49 ± 19 † | tied (not significant) (by e1c/evo-sensitivity@1.25MB) | inconclusive: no difference demonstrated |
| evo-sensitivity finalist @1.25 MB | 1.25 MB (≤) | evolved mixed precision | evo-sensitivity | fresh seeds (confirmation) (100001, 100002) | -29 ± 19 † | Pareto-optimal | inconclusive: no difference demonstrated |
| small Q5 | 1.13 MB | QAT distillation | 0.95:int8,0.05:ternary | screening only (1) | -64 ± 36 | Pareto-optimal | — |
| small U2 | 1.02 MB | post-training quantisation | usage-tiered 90% int8, 10% int4, 0% zero | screening only (1) | -149 ± 42 | dominated (by e1c/evo-sensitivity@1.00MB) | — |
| evo-activity finalist @1.00 MB | 1.00 MB (≤) | evolved mixed precision | evo-activity | fresh seeds (confirmation) (100001, 100002) | -118 ± 21 † | dominated (by e1c/evo-sensitivity@1.00MB) | — |
| evo-sensitivity finalist @1.00 MB | 1.00 MB (≤) | evolved mixed precision | evo-sensitivity | fresh seeds (confirmation) (100001, 100002) | -69 ± 20 † | Pareto-optimal | superiority: e1c/evo-sensitivity@1.00MB confirmed better |
| small K4 | 0.98 MB | post-training quantisation | uniform mr2 g64 | screening only (1) | unmeasurable | unmeasurable | — |
| small Q4 | 0.95 MB | QAT distillation | 0.9:int8,0.1:ternary | screening only (1) | -113 ± 35 | Pareto-optimal | — |
| small Q2 | 0.95 MB | QAT distillation | 0.9:int8,0.1:ternary | screening only (1) | -151 ± 41 | Pareto-optimal | — |
| small Q1 | 0.90 MB | QAT distillation | all ternary | screening only (1) | -342 ± 68 | dominated (by sf18-small/Q3) | — |
| small Kt | 0.86 MB | post-training quantisation | uniform ternary g64 | screening only (1) | -759 ± 223 | dominated (by sf18-small/Q3) | — |
| small Q3 | 0.81 MB | QAT distillation | 0.8:int8,0.2:ternary | screening only (1) | -233 ± 53 | dominated (by e1c/evo-sensitivity@0.75MB) | — |
| evo-activity finalist @0.75 MB | 0.75 MB (≤) | evolved mixed precision | evo-activity | fresh seeds (confirmation) (100001, 100002) | -235 ± 26 † | dominated (by e1c/evo-sensitivity@0.75MB) | — |
| evo-sensitivity finalist @0.75 MB | 0.75 MB (≤) | evolved mixed precision | evo-sensitivity | fresh seeds (confirmation) (100001, 100002) | -174 ± 23 † | Pareto-optimal | superiority: e1c/evo-sensitivity@0.75MB confirmed better |
| small M1 | 0.69 MB | post-training quantisation | uniform ternary g64 | screening only (1) | -676 ± 207 | Pareto-optimal | — |
| small Kb | 0.68 MB | post-training quantisation | uniform binary g64 | screening only (1) | unmeasurable | unmeasurable | — |

† summary figures copied from a report; counts not yet imported.

## Strength vs SF18 big net (original): equal nodes

| Model | Size | Method | Allocation | Evidence (seeds) | Elo | Pareto | Claim verdict |
|---|---|---|---|---|---|---|---|
| big K1 | 69.68 MB | post-training quantisation | uniform int16 | screening only (1) | -0 (no interval) | tied (not significant) (by sf18-big/K2) | — |
| big K2 | 69.53 MB | post-training quantisation | uniform int8 g64 | screening only (1) | +2 ± 28 | Pareto-optimal | — |
| big K3 | 39.25 MB | post-training quantisation | uniform int4 g64 | screening only (1) | -89 ± 34 | Pareto-optimal | — |
| big K4 | 23.63 MB | post-training quantisation | uniform mr2 g64 | screening only (1) | -1040 ± 1974 | tied (not significant) (by sf18-big/M1) | — |
| big Kt | 18.61 MB | post-training quantisation | uniform ternary g64 | screening only (1) | -486 ± 96 | Pareto-optimal | — |
| big M1 | 18.24 MB | post-training quantisation | uniform ternary g64 | screening only (1) | -512 ± 105 | Pareto-optimal | — |
| big Kb | 14.75 MB | post-training quantisation | uniform binary g64 | screening only (1) | unmeasurable | unmeasurable | — |

† summary figures copied from a report; counts not yet imported.

## Statistical audit

### E1 confirmation: sensitivity vs activity bit allocation

Protocol: `prereg/e1-confirm.json`, judged at the confirmation stage.

- **pass** seed-separation: screening [1, 2, 11], confirmation [100001, 100002] and final [200001, 200002] are disjoint
- **pass** seed-separation: no claim model's results use a seed outside its stage
- **info** preregistration: frozen 2026-12-19T18:10:03Z; confirmation results carry no timestamps to compare
- **info** preregistration: protocol recorded in commit cda7e4b
- **info** multiple-comparisons: the protocol names no correction; Holm within each of its declared families (primary: 4 claims) is reported alongside

| Claim | Kind | Family | Result | Verdict | Holm (within family) |
|---|---|---|---|---|---|
| 0.75 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | primary | diff +61.0 vs threshold 34.7; per seed +109.0, +15.0 | **superiority**: e1c/evo-sensitivity@0.75MB confirmed better | p_adj 0.0023 of 4 (survives) |
| 1.00 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | primary | diff +49.0 vs threshold 29.0; per seed +35.0, +63.0 | **superiority**: e1c/evo-sensitivity@1.00MB confirmed better | p_adj 0.0028 of 4 (survives) |
| 1.25 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | primary | diff +20.0 vs threshold 26.9; per seed +29.0, +10.0 | **inconclusive**: no difference demonstrated | p_adj 0.2892 of 4 (does not survive) |
| 1.50 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | primary | diff -9.0 vs threshold 26.9; per seed -8.0, -10.0 | **inconclusive**: no difference demonstrated | p_adj 0.5115 of 4 (does not survive) |

- primary-0.75MB: **warn** evidence: summary-only figures (copied from a report); counts and opening-level pairing not available until the full results are imported
- primary-0.75MB: **warn** seed-consistency: per-seed differences +109.0, +15.0: Cochran Q p=0.008 (per-seed errors approximated from the pooled one, equal pairs per seed); the seeds agree on the sign but not on the size
- primary-1.00MB: **warn** evidence: summary-only figures (copied from a report); counts and opening-level pairing not available until the full results are imported
- primary-1.25MB: **warn** evidence: summary-only figures (copied from a report); counts and opening-level pairing not available until the full results are imported
- primary-1.50MB: **warn** evidence: summary-only figures (copied from a report); counts and opening-level pairing not available until the full results are imported

### E1 budget ladder 1.75-2.9 MB (chess lab plan)

Protocol: `prereg/e1-ladder.json`, judged at the confirmation stage.

- **pass** seed-separation: screening [], confirmation [300001, 300002] and final [200001, 200002] are disjoint
- **pass** seed-separation: no claim model's results use a seed outside its stage
- **info** preregistration: frozen 2026-12-19T20:17:57Z; confirmation results carry no timestamps to compare
- **info** preregistration: protocol recorded in commit 6fb4be6

| Claim | Kind | Family | Result | Verdict | Holm (within family) |
|---|---|---|---|---|---|
| 1.75 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | primary | no data yet | **pending** |  |
| 1.75 MB evo-activity: not measurably weaker than the original within -20 Elo (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | non-inferiority | no data yet | **pending** |  |
| 1.75 MB evo-sensitivity: not measurably weaker than the original within -20 Elo (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | non-inferiority | no data yet | **pending** |  |
| 2.00 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | primary | no data yet | **pending** |  |
| 2.00 MB evo-activity: not measurably weaker than the original within -20 Elo (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | non-inferiority | no data yet | **pending** |  |
| 2.00 MB evo-sensitivity: not measurably weaker than the original within -20 Elo (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | non-inferiority | no data yet | **pending** |  |
| 2.50 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | primary | no data yet | **pending** |  |
| 2.50 MB evo-activity: not measurably weaker than the original within -20 Elo (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | non-inferiority | no data yet | **pending** |  |
| 2.50 MB evo-sensitivity: not measurably weaker than the original within -20 Elo (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | non-inferiority | no data yet | **pending** |  |
| 2.90 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | primary | no data yet | **pending** |  |
| 2.90 MB evo-activity: not measurably weaker than the original within -20 Elo (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | non-inferiority | no data yet | **pending** |  |
| 2.90 MB evo-sensitivity: not measurably weaker than the original within -20 Elo (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | non-inferiority | no data yet | **pending** |  |


### Distillation match D1 vs the original small net (chess lab plan)

Protocol: `prereg/e1-distill.json`, judged at the confirmation stage.

- **pass** seed-separation: screening [], confirmation [400001, 400002] and final [] are disjoint
- **pass** seed-separation: no claim model's results use a seed outside its stage
- **info** preregistration: frozen 2026-12-19T20:28:39Z; confirmation results carry no timestamps to compare
- **info** preregistration: protocol recorded in commit 6fb4be6 (plan 20:17:57Z; amendment 603deb9 at 20:28:39Z, first D1 game 20:29:03Z)

| Claim | Kind | Family | Result | Verdict | Holm (within family) |
|---|---|---|---|---|---|
| D1 is stronger than the original: pooled 95% interval above 0 AND both seeds positive | superiority | primary | no data yet | **pending** |  |
| Shared-opponent check: D1 and the original each vs stock SF18, 250 pairs per seed (reported, not a decision rule) | difference | secondary | no data yet | **pending** |  |


## Registered plans (not run)

- **Distillation match and what it means for N1a** (`distill/distill-v1.json`): frozen by the chess lab (prereg/e1-distill.json mirrors it); runs on cloud CPU after the finalists
- **N1a: distil wider NNUEs from the big net (GPU)** (`distill/n1a.json`): specified, not started; justified only by a GO from distill-v1; needs a GPU source decision
