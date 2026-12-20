# Diagnostic training experiment 1 (2026-12-20)

The user started all four arms at 17:30Z. The plan is in `league/ideas/EXPERIMENT.md`. The data is library `ideas/1` (4,243 records; the train split only, except in the held-out tier).

## Verdict

**No arm improves on D1.** S, V and SV all fail the gate under both conditions.

- Arm V is weaker than D0 at equal nodes and at equal time. Arm V is D1 fine-tuned on the library's evaluation lessons.
  - V vs D0: equal nodes −53 [−97, −10], equal time −100 [−134, −67].
  - SV is the same: −70 at equal nodes and −117 at equal time.
- On held-out library positions, arm V does find more of the "better" moves: 18% → 24% overall, and evaluation lessons 9% → 14%. But it also gets more ambiguous (C) positions "right", 22% → 30%, and those moves were never confirmed better.
  - So V learned to agree with the deep engine on positions like these. It did not learn to play better chess.
  - This is the failure the library tier was built to expose. The tier alone never promotes anything, and here it would have misled.
- Arm S is a null.
  - SPSA did not improve its own training objective: 24.9% → 24.0% hit rate.
  - That objective is too flat and too discrete at a few hundred positions per evaluation.
  - S vs D0 is +4 [−37, +46] at equal nodes and −6 [−26, +15] at equal time.

## What was built

| arm | search | net |
|---|---|---|
| D0 | SF18 margins on the tune binary (bench 3221730 = D1's binary) | D1 |
| S | 15 SPSA-tuned margins (razoring, futility, null move, LMR base, capture/quiet futility, SEE, singular, qsearch futility) | D1 |
| V | SF18 | D1 fine-tuned: 67,451 big-net rows from fresh-run games (seeds 830002-3, not in the library) + 1,093 library positions (555 train evaluation labels, both children walked along the deep PV to a quiet position, deep SF18 1M-node score converted to internal units) repeated to 20% (1:4), 8 epochs, 155 steps, `e1b/train.py --scheme none` |
| SV | the S margins | the V net |

Arm S details:
- The objective is the hit rate at D1's own node budget with a fresh hash. Targets are the 836 train `search_*` labels, with 110 control positions where D1's move held up (an amendment so that tuning could not simply make D1 change its mind everywhere).
- SPSA seed 850101, 300 iterations. A first run with step scale 1.0 was stopped after 20 iterations as a random walk, and the run restarted at 0.1.

Fine-tune check for V:
- Validation error against the big net on held-out games fell 0.118 → 0.113 (win-probability error), so V did not forget its distillation.
- Win-probability error on held-out library positions: 0.210 → 0.198.
- Pairwise preference for the better child: 27% → 35% held-out, 31% → 64% train. That gap means it overfits the library.

Matches:
- Fresh seeds 850001-2, sets uho/noob3/eight, 20 pairs per set and seed, so 120 pairs per cell.
- Equal nodes n2048 and equal time tc5+0.05 with 10 ms overhead for everyone.
- One thread each. Holm across the 3 arms at one-sided 0.025.

## equal_nodes (n2048)

| arm | vs | score | Elo [95%] | as white / as black (W-D-L) | one-sided p | Holm pass |
|---|---|---|---|---|---|---|
| S (search) | D0 | 121.5/240 | +4 [-37, +46] | 51-18-51 / 53-17-50 | 0.418 | no |
| S (search) | sf18 | 16.5/240 | -453 [-555, -385] | 4-7-109 / 6-6-108 |  |  |
| V (evaluation) | D0 | 102/240 | -53 [-97, -10] | 43-14-63 / 41-22-57 | 0.992 | no |
| V (evaluation) | sf18 | 7/240 | -609 [-786, -521] | 3-2-115 / 1-4-115 |  |  |
| SV (both) | D0 | 96/240 | -70 [-112, -31] | 40-19-61 / 38-17-65 | 1 | no |
| SV (both) | sf18 | 10.5/240 | -536 [-656, -463] | 3-9-108 / 0-6-114 |  |  |

D0 vs SF18: 11/240, -527 [-653, -452].

| arm | Elo vs SF18 minus D0's [95%] | not worse |
|---|---|---|
| S (search) | +75 [-57, +206] | yes |
| V (evaluation) | -82 [-248, +85] | yes |
| SV (both) | -8 [-148, +131] | yes |

## equal_time (tc5+0.05)

| arm | vs | score | Elo [95%] | as white / as black (W-D-L) | one-sided p | Holm pass |
|---|---|---|---|---|---|---|
| S (search) | D0 | 118/240 | -6 [-26, +15] | 27-79-14 / 12-79-29 | 0.711 | no |
| S (search) | sf18 | 17.5/240 | -442 [-511, -390] | 1-26-93 / 0-7-113 |  |  |
| V (evaluation) | D0 | 86.5/240 | -100 [-134, -67] | 22-54-44 / 14-47-59 | 1 | no |
| V (evaluation) | sf18 | 17/240 | -447 [-512, -398] | 0-21-99 / 1-11-108 |  |  |
| SV (both) | D0 | 81/240 | -117 [-150, -86] | 16-62-42 / 13-42-65 | 1 | no |
| SV (both) | sf18 | 13.5/240 | -490 [-568, -434] | 1-15-104 / 0-10-110 |  |  |

D0 vs SF18: 21/240, -407 [-468, -360].

| arm | Elo vs SF18 minus D0's [95%] | not worse |
|---|---|---|
| S (search) | -34 [-115, +46] | yes |
| V (evaluation) | -40 [-118, +39] | yes |
| SV (both) | -83 [-168, +3] | yes |

## Gate

| arm | improvement (both conditions, Holm, not worse vs SF18) |
|---|---|
| S (search) | not demonstrated |
| V (evaluation) | not demonstrated |
| SV (both) | not demonstrated |

## Held-out library tier (diagnostic only, never promotes)

Share of held-out positions where the arm, at D1's own node budget with a fresh hash, plays the labelled better move. `C` = ambiguous positions (calibration: a rise there is drift, not learning).

| arm | all labels | evaluation | search_selection | search_budget | C (calibration) |
|---|---|---|---|---|---|
| D0 | 17.9% (n 318) | 8.8% (n 113) | 31.6% (n 117) | 11.4% (n 88) | 21.6% (n 37) |
| S | 19.2% (n 318) | 8.0% (n 113) | 33.3% (n 117) | 14.8% (n 88) | 24.3% (n 37) |
| V | 23.9% (n 318) | 14.2% (n 113) | 31.6% (n 117) | 26.1% (n 88) | 29.7% (n 37) |
| SV | 23.3% (n 318) | 16.8% (n 113) | 30.8% (n 117) | 21.6% (n 88) | 32.4% (n 37) |

## Arm S tuning

SPSA seed 850101, 300 iterations, step scale 0.1. Training objective (hit rate on 946 train items): 24.9% at SF18 defaults, 24.0% tuned.

| margin | SF18 | tuned |
|---|---|---|
| razorA | 485 | 461 |
| razorB | 281 | 261 |
| futBase | 76 | 80 |
| futTtMiss | 23 | 22 |
| nmpDepth | 18 | 19 |
| nmpBase | 350 | 333 |
| lmrBase | 714 | 724 |
| capFutA | 232 | 212 |
| capFutB | 217 | 208 |
| capSee | 166 | 159 |
| qFutA | 42 | 39 |
| qFutB | 127 | 138 |
| singA | 53 | 56 |
| singB | 75 | 75 |
| qsFut | 351 | 270 |

## What this says about the next step

- **Evaluation.** A few hundred deep-search labels, trained into a static net, pull it towards search scores in sharp, unusual positions. This is the same failure as C1 (−87 vs the original). E1's earlier finding stands: D1's net benefits from big-net static targets, not from search-score targets.
- **Search.** E1 blames search for 78% of losses, but tuning margins on missed moves does not move strength. The "search" losses are mostly budget and history effects (58% of turning moves are not reproduced by a fresh search), not margin settings that a tuner can fix.
- **The library stays useful as an evaluation set.** It recorded V's drift before any game was played.

## Files

- Project files `chess-league/experiment-1/`: standings, held-out tier, SPSA log, arm V data info, the V net (GPL-derived, not committed).
- Reproduce:
  - `league/patches/sf18-tune-margins.patch` on top of the chess lab's patched SF18.
  - `python -m league.train_search` for SPSA and the tier.
  - `python -m league.train_eval_data` for arm V data.
  - `e1b/train.py` for the fine-tune.
  - `python -m league.experiment_report` for this report.
