# Model Strength Observatory report

Generated 2026-12-19T20:30:34Z from 34 models and 30 observations. Elo is each model against the reference named in the heading, ± the 95% interval (pentanomial pairs). Stage = the strongest evidence available: final > confirmation > screening. Screening estimates of selected winners are biased upwards (they were picked for scoring well).

## Strength vs SF18 small net (original)

| Model | Size | Method | Allocation | Stage (seeds) | Elo | Frontier | Status |
|---|---|---|---|---|---|---|---|
| small K2 | 2.98 MB | post-training quantisation | uniform int8 g64 | screening (1) | -2 ± 35 | tied (by sf18-small/K1) | screening |
| small K1 | 2.90 MB | post-training quantisation | uniform int16 | screening (1) | -0 (no interval) | frontier | screening |
| small K3s | 1.83 MB | post-training quantisation | uniform int4 g16 | screening (1) | -94 ± 39 | dominated (by sf18-small/U1) | screening |
| small K3 | 1.53 MB | post-training quantisation | uniform int4 g64 | screening (1) | -342 ± 67 | dominated (by sf18-small/U1) | screening |
| evo-activity finalist @1.50 MB | 1.50 MB (≤) | evolved mixed precision | evo-activity | confirmation (100001, 100002) | -26 ± 19 † | frontier | inconclusive |
| evo-sensitivity finalist @1.50 MB | 1.50 MB (≤) | evolved mixed precision | evo-sensitivity | confirmation (100001, 100002) | -35 ± 19 † | tied (by e1c/evo-activity@1.50MB) | inconclusive |
| small U1 | 1.36 MB | post-training quantisation | usage-tiered 95% int8, 5% int4, 0% ternary | screening (1) | -36 ± 19 | tied (by e1c/evo-sensitivity@1.25MB) | screening |
| evo-activity finalist @1.25 MB | 1.25 MB (≤) | evolved mixed precision | evo-activity | confirmation (100001, 100002) | -49 ± 19 † | tied (by e1c/evo-sensitivity@1.25MB) | inconclusive |
| evo-sensitivity finalist @1.25 MB | 1.25 MB (≤) | evolved mixed precision | evo-sensitivity | confirmation (100001, 100002) | -29 ± 19 † | frontier | inconclusive |
| small Q5 | 1.13 MB | QAT distillation | 0.95:int8,0.05:ternary | screening (1) | -64 ± 36 | frontier | screening |
| small U2 | 1.02 MB | post-training quantisation | usage-tiered 90% int8, 10% int4, 0% zero | screening (1) | -149 ± 42 | dominated (by e1c/evo-sensitivity@1.00MB) | screening |
| evo-activity finalist @1.00 MB | 1.00 MB (≤) | evolved mixed precision | evo-activity | confirmation (100001, 100002) | -118 ± 21 † | dominated (by e1c/evo-sensitivity@1.00MB) | failed |
| evo-sensitivity finalist @1.00 MB | 1.00 MB (≤) | evolved mixed precision | evo-sensitivity | confirmation (100001, 100002) | -69 ± 20 † | frontier | confirmed |
| small K4 | 0.98 MB | post-training quantisation | uniform mr2 g64 | screening (1) | unmeasurable | unmeasurable | screening |
| small Q4 | 0.95 MB | QAT distillation | 0.9:int8,0.1:ternary | screening (1) | -113 ± 35 | frontier | screening |
| small Q2 | 0.95 MB | QAT distillation | 0.9:int8,0.1:ternary | screening (1) | -151 ± 41 | frontier | screening |
| small Q1 | 0.90 MB | QAT distillation | all ternary | screening (1) | -342 ± 68 | dominated (by sf18-small/Q3) | screening |
| small Kt | 0.86 MB | post-training quantisation | uniform ternary g64 | screening (1) | -759 ± 223 | dominated (by sf18-small/Q3) | screening |
| small Q3 | 0.81 MB | QAT distillation | 0.8:int8,0.2:ternary | screening (1) | -233 ± 53 | dominated (by e1c/evo-sensitivity@0.75MB) | screening |
| evo-activity finalist @0.75 MB | 0.75 MB (≤) | evolved mixed precision | evo-activity | confirmation (100001, 100002) | -235 ± 26 † | dominated (by e1c/evo-sensitivity@0.75MB) | failed |
| evo-sensitivity finalist @0.75 MB | 0.75 MB (≤) | evolved mixed precision | evo-sensitivity | confirmation (100001, 100002) | -174 ± 23 † | frontier | confirmed |
| small M1 | 0.69 MB | post-training quantisation | uniform ternary g64 | screening (1) | -676 ± 207 | frontier | screening |
| small Kb | 0.68 MB | post-training quantisation | uniform binary g64 | screening (1) | unmeasurable | unmeasurable | screening |

† summary figures copied from a report; counts not yet imported.

## Strength vs SF18 big net (original)

| Model | Size | Method | Allocation | Stage (seeds) | Elo | Frontier | Status |
|---|---|---|---|---|---|---|---|
| big K1 | 69.68 MB | post-training quantisation | uniform int16 | screening (1) | -0 (no interval) | tied (by sf18-big/K2) | screening |
| big K2 | 69.53 MB | post-training quantisation | uniform int8 g64 | screening (1) | +2 ± 28 | frontier | screening |
| big K3 | 39.25 MB | post-training quantisation | uniform int4 g64 | screening (1) | -89 ± 34 | frontier | screening |
| big K4 | 23.63 MB | post-training quantisation | uniform mr2 g64 | screening (1) | -1040 ± 1974 | tied (by sf18-big/M1) | screening |
| big Kt | 18.61 MB | post-training quantisation | uniform ternary g64 | screening (1) | -486 ± 96 | frontier | screening |
| big M1 | 18.24 MB | post-training quantisation | uniform ternary g64 | screening (1) | -512 ± 105 | frontier | screening |
| big Kb | 14.75 MB | post-training quantisation | uniform binary g64 | screening (1) | unmeasurable | unmeasurable | screening |

† summary figures copied from a report; counts not yet imported.

## Statistical audit

### E1 confirmation: sensitivity vs activity bit allocation

Protocol: `prereg/e1-confirm.json`, judged at the confirmation stage.

- **pass** seed-separation: screening [1, 2, 11], confirmation [100001, 100002] and final [200001, 200002] are disjoint
- **pass** seed-separation: no claim model's results use a seed outside its stage
- **info** preregistration: frozen 2026-12-19T18:10:03Z; confirmation results carry no timestamps to compare
- **info** preregistration: protocol recorded in commit cda7e4b
- **info** multiple-comparisons: the protocol names no correction; Holm over its 4 claims is reported alongside

| Claim | Kind | Result | Verdict | Holm |
|---|---|---|---|---|
| 0.75 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | diff +61.0 vs threshold 34.7; per seed +109.0, +15.0 | **confirmed** | p_adj 0.0023 (survives) |
| 1.00 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | diff +49.0 vs threshold 29.0; per seed +35.0, +63.0 | **confirmed** | p_adj 0.0028 (survives) |
| 1.25 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | diff +20.0 vs threshold 26.9; per seed +29.0, +10.0 | **inconclusive** | p_adj 0.2892 (does not survive) |
| 1.50 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | diff -9.0 vs threshold 26.9; per seed -8.0, -10.0 | **inconclusive** | p_adj 0.5115 (does not survive) |

- primary-0.75MB: **warn** evidence: summary-only figures (copied from a report); counts and opening-level pairing not available until the full results are imported
- primary-0.75MB: **warn** seed-consistency: per-seed differences +109.0, +15.0: Cochran Q p=0.008 (per-seed errors approximated from the pooled one, equal pairs per seed); the seeds agree on the sign but not on the size
- primary-1.00MB: **warn** evidence: summary-only figures (copied from a report); counts and opening-level pairing not available until the full results are imported
- primary-1.25MB: **warn** evidence: summary-only figures (copied from a report); counts and opening-level pairing not available until the full results are imported
- primary-1.50MB: **warn** evidence: summary-only figures (copied from a report); counts and opening-level pairing not available until the full results are imported

### Distillation match D1 vs the original small net (chess lab plan)

Protocol: `prereg/e1-distill.json`, judged at the confirmation stage.

- **pass** seed-separation: screening [], confirmation [400001, 400002] and final [] are disjoint
- **pass** seed-separation: no claim model's results use a seed outside its stage
- **info** preregistration: frozen 2026-12-19T20:35:00Z; confirmation results carry no timestamps to compare
- **info** preregistration: protocol recorded in commit 6fb4be6 (+ amendment 603deb9 at 20:40Z, before any game)

| Claim | Kind | Result | Verdict | Holm |
|---|---|---|---|---|
| D1 is stronger than the original: pooled 95% interval above 0 AND both seeds positive | superiority | no data yet | **pending** |  |
| Shared-opponent check: D1 and the original each vs stock SF18, 250 pairs per seed (reported, not a decision rule) | difference | no data yet | **pending** |  |


### E1 budget ladder 1.75-2.9 MB (chess lab plan)

Protocol: `prereg/e1-ladder.json`, judged at the confirmation stage.

- **pass** seed-separation: screening [], confirmation [300001, 300002] and final [200001, 200002] are disjoint
- **pass** seed-separation: no claim model's results use a seed outside its stage
- **info** preregistration: frozen 2026-12-19T20:35:00Z; confirmation results carry no timestamps to compare
- **info** preregistration: protocol recorded in commit 6fb4be6

| Claim | Kind | Result | Verdict | Holm |
|---|---|---|---|---|
| 1.75 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | no data yet | **pending** |  |
| 1.75 MB evo-activity: not measurably weaker than the original (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | no data yet | **pending** |  |
| 1.75 MB evo-sensitivity: not measurably weaker than the original (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | no data yet | **pending** |  |
| 2.00 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | no data yet | **pending** |  |
| 2.00 MB evo-activity: not measurably weaker than the original (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | no data yet | **pending** |  |
| 2.00 MB evo-sensitivity: not measurably weaker than the original (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | no data yet | **pending** |  |
| 2.50 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | no data yet | **pending** |  |
| 2.50 MB evo-activity: not measurably weaker than the original (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | no data yet | **pending** |  |
| 2.50 MB evo-sensitivity: not measurably weaker than the original (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | no data yet | **pending** |  |
| 2.90 MB: evo-sensitivity finalist differs from evo-activity finalist | difference | no data yet | **pending** |  |
| 2.90 MB evo-activity: not measurably weaker than the original (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | no data yet | **pending** |  |
| 2.90 MB evo-sensitivity: not measurably weaker than the original (pooled 95% lower end > -20 and both seeds > -20) | non_inferiority | no data yet | **pending** |  |


## Registered plans (not run)

- **Distillation match and what it means for N1a** (`distill/distill-v1.json`): frozen by the chess lab (prereg/e1-distill.json mirrors it); runs on cloud CPU after the finalists
- **N1a: distil wider NNUEs from the big net (GPU)** (`distill/n1a.json`): specified, not started; justified only by a GO from distill-v1; needs a GPU source decision
