# Distillation registry and N1a specification

Nothing here has been run. It records what the next stage needs so it can
start as soon as the E1 lab has a free CPU slot, and so its pass rules exist
before any of its games are played.

## Registered models

| Model | Size | Layout | Training provenance | Speed |
|---|---|---|---|---|
| `sf18-small/K0`, SF18 small net (original) | 3,519,630 bytes file; 2.90 MB packed+xz | HalfKAv2_hm 22,528 → 128 ×2, 8 layer stacks; 2.88M feature-transformer weights + 0.18M PSQT | Stockfish 18 release net `nn-37f18f62d772` (recovered from npm stockfish@18.0.8, SHA verified, bench 2050811) | bench 1.58M nps on the cloud lab |
| `e2g1/small-bigteacher`, small net distilled from the big net | same layout as the original (exact bytes to record) | same | E2 gate 1 single-net control: student initialised from the original, trained on the big net's static evals (`e1b/data.py --teacher big`, `e1b/train.py`, commit `5e5a42d`); win-probability error vs the big net 0.090 → 0.074 | to measure (expected equal) |
| `sf18-big/K0`, SF18 big net (original) | 108,919,594 bytes file | FullThreats 79,856 + HalfKAv2_hm 22,528 → 1,024 ×2 | Stockfish 18 release net `nn-c288c895ea92` | — |

Still to confirm for the distilled net (listed under `training.to_confirm` in
its card): the exact file and SHA-256 under `/tmp/clw/g1-*`, the precision of
the exported net, training positions/epochs/seed, and which openings started
the games its training positions came from.

## `distill-v1`: the equal-budget match

**Question.** At equal size and equal search, does distilling the small net
from the big net make it stronger than the original?

**Equal budget.** Same layout and file size, same Stockfish 18 binary and
patch, 1 thread, 16 MB hash, 20,000 nodes per move for both, the same openings
and seeds on both sides of every pair. Equal speed is checked, not assumed: if
the two nets' bench nps differ by more than 2%, an equal-time match (10+0.1) is
added.

**Seeds.** No screening stage, because the candidate was fixed before any game
(selected on static error only). Confirmation seeds 300001 and 300002 (500
pairs each), an optional second look on 300003 and 300004, and final seeds
400001 and 400002 reserved. E1's seeds (100001–2, 200001–2) are not reused.

**Primary claim.** The distilled net is stronger: lower bound > 0 Elo at
z = 2.178 (the Pocock boundary for two looks at an overall 5%), and every seed
positive. The secondary claim, equivalence within ±15 Elo, is reported but is
outside the correction family.

**Power and cost.** Pair-score sd near the original is about 0.27 (E1's K2 and
U1 matches), so 1,000 pairs give ±11.6 Elo. A true +15 Elo is detected at look
1 with about 64% probability and by look 2 with about 92%. Look 1 is 2,000
games, about 30–35 minutes on the 4-vCPU cloud lab.

**Contamination checks.** If any test opening also started a game whose
positions were used for training, report the overlap and re-run the primary on
the openings that did not. Evaluation and decision sets were already excluded
from training.

## What result would justify N1a

| Outcome | Rule | Consequence |
|---|---|---|
| **GO** | Primary confirmed at look 1 or 2, AND the re-measure on final seeds 400001–2 (500 pairs each) has a point estimate above 0 | Distilling at larger widths (N1a-1) is justified |
| **Equivalent** | ±15 Elo equivalence confirmed | A better teacher adds nothing at width 128. N1a becomes a pure capacity bet that this experiment does not support: your decision |
| **NO-GO** | Upper bound below 0 | Distillation from the big net hurts at width 128. Stop and look at data coverage (endgames) before spending on a GPU |
| **Inconclusive** | Neither after look 2 | Report the interval; no further extension without a new protocol |

## `n1a`: wider students (GPU)

| Rung | Inputs | Widths | Feature-transformer weights | Opponents | Gate |
|---|---|---|---|---|---|
| N1a-1 | HalfKAv2_hm (small-net inputs) | 256, 512 | 5.8M, 11.5M | original small net, distilled width 128 | each width beats the width below at equal nodes on fresh seeds, then reported at equal time |
| N1a-2 | HalfKAv2_hm | 1,024 | 23.1M | original small net, SF18 big net | as N1a-1, also placed against the big net |
| N1a-3 | FullThreats + HalfKAv2_hm (big-net inputs), as in the N1 spec | 1,536, 2,048 | 157M, 210M | SF18 big net | positive Elo vs the big net at equal nodes, then a separate equal-time measurement |

The first rung whose gate fails, or stays inconclusive after its predeclared
looks, stops the ladder. Gates are never re-tuned against the same data.

**GPU requirements.**

- **Memory.** Weights, gradients and Adam state (16 bytes per parameter)
  dominate: about 0.2 GB at width 512, 0.4 GB at 1,024 and 3.4 GB for the
  big-input 2,048 net, plus batch activations. N1a-1 and N1a-2 fit any 6 GB or
  larger GPU (the laptop's GTX 1060, a Kaggle T4). N1a-3 wants 16 GB or more
  (T4, RTX 4090, A100).
- **Trainer.** nnue-pytorch (official-stockfish), or the chess lab's e1b
  trainer extended to other widths. The sparse feature-transformer kernels need
  CUDA.
- **Time.** N1a-1 and N1a-2: an estimated few hours per width on a T4 for
  about 1B samples. This is unverified, so measure it on a short run first.
  N1a-3: about 1–3 days per width on an RTX 4090, roughly $20–65 (the N1 spec's
  estimate, within a factor of 2).
- **Sources.** Kaggle T4 (free quota, 12-hour sessions with checkpoints, needs
  your yes in the runner thread), a GPU rented by the hour (an RTX 4090 at about
  $0.89/h), or the laptop's GTX 1060 for N1a-1 only (needs your explicit go and
  a thermal check).
- **Data.** Big-net static evals cost about 42,000 positions/s on 4 vCPUs, so
  100M labels take about 40 minutes. Search-scored Stockfish binpacks on
  Hugging Face are the alternative. At about 13 GB per 100M positions in the
  e1b format (an estimate), labels are generated or streamed where the GPU is,
  because the cloud container's disk is small and ephemeral.
- **CPU side.** Matches stay on CPU. A wider net slows the search, so every rung
  reports bench nps and plays an equal-time match (10+0.1) as well as the
  equal-nodes one.
