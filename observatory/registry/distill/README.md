# Distillation registry and N1a specification

Nothing here has been run. It records what the next stage needs so it can
start as soon as the E1 lab has a free CPU slot, and so its pass rules exist
before any of its games are played.

## Registered models

| Model | Size | Layout | Training provenance | Speed |
|---|---|---|---|---|
| `sf18-small/K0`, SF18 small net (original) | 3,519,630 bytes file; 2.90 MB packed+xz | HalfKAv2_hm 22,528 → 128 ×2, 8 layer stacks; 2.88M feature-transformer weights + 0.18M PSQT | Stockfish 18 release net `nn-37f18f62d772` (recovered from npm stockfish@18.0.8, SHA verified, bench 2050811) | bench 1.58M nps on the cloud lab |
| `e2g1/small-bigteacher`, D1 (g1-Gp): small net distilled from the big net | same layout and integer format as the original (export scheme none) | same | Initialised from the original; 6 epochs (g1-G) + 3 (g1-Gp), batch 4,096, on 619,276 positions from 8,340 games, big-net static evals as targets, 5% validation held out by game, data seed 2 (`e1b/train.py`, `e1b/data.py --teacher big`, commit `5e5a42d`). Win-probability error vs the big net 0.090 → 0.074. SHA-256 `8de27d6d…`, file `/tmp/clw/g1-Gp/net.nnue` | expected equal (same layout); measured by bench before the match |
| `sf18-big/K0`, SF18 big net (original) | 108,919,594 bytes file | FullThreats 79,856 + HalfKAv2_hm 22,528 → 1,024 ×2 | Stockfish 18 release net `nn-c288c895ea92` | — |
| `sf18-stock`, Stockfish 18 stock | both nets | big net, small net for simple positions (auto mode) | Stockfish 18 release | shared opponent |

## `distill-v1`: the equal-budget match

The chess lab froze this match in its own plan before this registry existed
(`results/e1-ladder-plan.json` on GeneralKnowledge/1060 branch
`claude/project-thread-r7kwmj`, commit `6fb4be6`, amended in `603deb9` before
any game). `prereg/e1-distill.json` mirrors it; the lab's file is
authoritative.

**Question.** At equal size and equal search, does D1 play stronger than the
original?

**Equal budget.** Same layout, integer format and file size, the same
Stockfish 18 binary and patch in small-net mode, 20,000 nodes per move for
both, and the same openings and seeds on both sides of every pair. Both nets'
bench nps are recorded; if they differ by more than 2%, an equal-time match is
added.

**Openings.** `UHO_distill_disjoint.epd`: UHO_Lichess_4852_v1 minus the 1,599
start positions of the 8,340 games D1's training positions came from (2,630,437
openings left, SHA-256 `ea1834c5…`).

**Seeds.** 400001 and 400002, 500 pairs each. D1 is one predeclared candidate
with no selection step, so these are its confirmation and there is no separate
final set. The budget ladder uses 300001–2; E1's final seeds 200001–2 stay
untouched.

**Rule.** D1 is stronger only if the pooled 95% interval lies above 0 AND both
seeds are positive. **Shared-opponent check** (reported, not a decision rule):
D1 and the original each play stock SF18, 250 pairs per seed.

**Power and cost.** Pair-score sd near the original is about 0.27 (E1's K2 and
U1 matches), so 1,000 pairs give about ±11.6 Elo. A true +15 Elo passes with
about 72% probability, +20 with about 92%. About an hour on the 4-vCPU cloud
lab for the primary and the shared-opponent check together.

## What result would justify N1a

| Outcome | Rule | Consequence |
|---|---|---|
| **D1 stronger** | pooled 95% interval above 0 and both seeds positive | Next run: the same-procedure control, trained toward the original small net instead of the big net (the lab's stated known limit) |
| **GO for N1a** | D1 also beats that control under the same rule | The gain comes from the big-net teacher, not from extra training. Distilling at larger widths (N1a-1) is justified |
| **Not stronger** | the interval includes 0, or a seed is negative | No N1a on this evidence. Not finding a difference is not equivalence; that would need its own margin and protocol |
| **Weaker** | interval below 0 | Stop and look at data coverage (endgames) before spending on a GPU |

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
