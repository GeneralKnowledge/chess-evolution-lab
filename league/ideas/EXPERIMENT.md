# Diagnostic training experiment (run 2026-12-20: no arm passed, see ../results/experiment-1.md)

The question: which kind of change makes D1 stronger, one aimed at how it searches, one
aimed at what it values, or both? E1 says about 70% of D1's losses are search failures and
28% evaluation failures, but that split comes from probes at fixed budgets. This
experiment tests it by intervention.

## Arms (equal effort per arm, one variable at a time)

| arm | search | evaluation net | what it tests |
|---|---|---|---|
| D0 | SF18 search, unchanged | D1, unchanged | control (same binary, same seeds) |
| S | tuned on `search_selection` and `search_budget` records | D1 | does better search fix the search lessons? |
| V | unchanged | D1 fine-tuned on `evaluation` records | does a better net fix the evaluation lessons? |
| SV | the S search | the V net | do they add up, or interact? |

- **S (search only).** The pruning and reduction margins that SF18 exposes in a tune build
  (LMR, futility, null-move and singular-extension margins) are tuned with SPSA. The
  objective is the share of train-split `search_*` records where D1 plays the investigated
  move at its own budget. The node budget stays fixed, so a win cannot come from searching
  more. Overfitting is guarded by the match gate below.
- **V (evaluation only).** D1 is fine-tuned from its own weights. The data is the
  train-split `evaluation` records: the position after each move, with the deep engine's
  score as the target, at confidence A or B only. It is mixed 1:4 with D1's original
  distillation data so D1 does not forget what it knows. The procedure is the same as
  D1's (distil-v2 settings), and the int8 deploy path is unchanged.
- **SV.** The S parameters with the V net. Nothing is re-tuned.

## Measures

1. **Held-out library** (`split = heldout`, never trained or tuned on). This is reported
   per lesson type and is a diagnostic tier, not a strength claim. It records:
   - the share of positions where the arm plays the investigated move (status `found`);
   - the share where it prefers that move when shown both;
   - the same on ambiguous (C) positions, as a calibration check: an arm that starts
     "finding" moves that are no better there is overfitting.
2. **Matches**, the strength claim. Each arm plays D0 head to head and the league's
   principal reference, SF 18:
   - at equal nodes (n2048) and at equal time (tc5+0.05, 10 ms overhead), reported apart;
   - on fresh seeds reserved now (850001-850002, search role), three opening sets, 120 pairs
     per cell;
   - with raw scores, colour split and 95% intervals;
   - with Holm correction across the 3 arms.
3. **Gate.** An arm counts as an improvement only if it beats D0 head to head, with the
   lower bound above 0, under both conditions, and is not worse against SF 18. The held-out
   library tier alone never promotes anything.

## Before it can run

- **Volume.** The first library has a few hundred records. Fine-tuning a net needs
  thousands of labelled positions, so the league first runs more games, as the fresh
  E0 run is starting to do. Arm S is cheaper and can start first.
- **Compute.** Arm V is a fine-tune of a small net on cloud CPU, the same as D1's student
  runs, so no GPU is needed. Matches use cloud CPU.
- **Approval.** The user approves the arms, seeds and gate before anything is trained.
