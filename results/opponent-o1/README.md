# O1 run 1: can we identify a hidden Stockfish configuration and predict its moves?

Seed 830001. 8 library opponents + 1 held-out opponent, 24 games each against the
sparring partner (Stockfish 18, Skill 14, 8k nodes), UHO openings, alternating colours,
capped at 160 plies: 216 games, 10,053 observed opponent moves. Per opponent: 12 games
fit the models, 4 calibrate, 8 test (64 library test games). Cloud CPU, 4 vCPU, ~1 hour.
Raw games and observer analysis: project files `chess-opponent/o1-run1/`.

Library: `sf18-n2k`, `sf18-n16k`, `sf18-n128k`, `sf17.1-n16k`, `sf16-n16k`,
`sf18-skill5`, `sf18-skill12` (16k nodes), `chessbot-grit` (ChessBot's Grit personality).
Held out (never trained on): `sf18-n48k`.

Three observer variants, same games:

* **none**: observer's own Stockfish 18 MultiPV analysis + style flags only.
* **fresh**: plus "simulators": the observer's own copies of the five deterministic
  library engines, run on each position with a fresh hash.
* **replay**: the simulators instead replay the whole game in order (same start
  position and move list, one process per game), as the opponent searched it.

## Simulators: how often does a copy of the engine play the engine's move?

| Opponent | its own simulator, fresh hash | its own simulator, game replay |
|---|---|---|
| sf18-n2k | 51.6% | 100% |
| sf18-n16k | 68.1% | 100% |
| sf18-n128k | 78.9% | 100% |
| sf17.1-n16k | 69.3% | 100% |
| sf16-n16k | 67.0% | 100% |

A node-limited single-thread engine is fully deterministic given the game history, but a
fresh-hash search of the same position matches it only 52-79% of the time: search history
and the hash table carry across moves. **Replay is the best case**: it works because
these opponents are deterministic (1 thread, fixed nodes, same binary). Under a clock, or
with several threads, exact replay cannot work, so the **fresh** column is the realistic
estimate until we test time-limited opponents.

## Identification (8-way, chance 12.5%)

| Moves seen | none | fresh | replay |
|---|---|---|---|
| 1 | 31% | 34% | 30% |
| 5 | 22% | 30% | 56% |
| 10 | 33% | 41% | 75% |
| 20 | 33% | 41% | 84% |
| whole game (~45 moves) | 48% | 61% | 97% |
| two games | 50% | 78% | 94% |

Mean posterior on the true opponent after a whole game: 0.39 / 0.59 / 0.95. Probabilities
are tempered (tau 2.0 / 1.5 / 1.0, calibrated on held-back games).

Without replay, the errors are between neighbours (16k vs 128k nodes, SF 17.1 vs SF 18
at 16k). Skill 5 is recognised in 7-8 of 8 games in every variant; Skill 12 in 5-7; Grit
in 6, 4 and 7 of 8 (none / fresh / replay).

Time per move as an extra signal lifts fresh from 61% to 70%, but under node limits time
trivially reveals the node budget, so this is reported only as a side result.

## Next-move prediction (64 library test games, 3,120 positions)

| Predictor | top-1 | top-3 | log-loss (nats) |
|---|---|---|---|
| Stockfish 18 top move at 128k nodes | 52.6% | 58.4% | 3.30 |
| Position-only model, fresh features | 59.0% | 82.4% | 1.35 |
| Online fingerprint, fresh | 58.9% | 82.9% | 1.29 |
| Oracle identity, fresh | 59.1% | 82.9% | 1.28 |
| Position-only model, replay features | 63.9% | 86.2% | 1.20 |
| Online fingerprint, replay | **77.2%** | **89.2%** | **0.71** |
| Oracle identity, replay | 78.6% | 89.5% | 0.68 |

"Online fingerprint" uses only the moves seen earlier in the same game (uniform start).
Paired bootstrap by game, online minus position-only: fresh top-1 -0.1 points
(95% CI -0.9 to +0.8), log-loss 0.056 nats better (0.035 to 0.077); replay top-1
+13.3 points (9.6 to 16.9), log-loss 0.49 nats better (0.40 to 0.58).

With replay, deterministic opponents are predicted at about 98% (top-1). The
weakened and Grit opponents stay hard to predict in every variant (Skill 5: 33-34%,
Skill 12: 47-53%, Grit: 37-46%): knowing who they are does not say which of their
candidate moves they will pick.

## Held-out opponent (sf18-n48k, 24 games)

| | none | fresh | replay |
|---|---|---|---|
| Top library match | n128k 16, n16k 4 | n128k 16, n16k 6 | **skill12 18** |
| Called "unknown" by the background hypothesis | 4% | 4% | **88%** |

Without replay, an unseen 48k-node engine is matched to its nearest neighbours (128k or
16k nodes), which is a sensible answer. With replay, the plain library posterior is
**confidently wrong** (Skill 12 in 18 of 24 games), which is the false-positive risk the
plan warned about. Adding the position-only model as an extra "unknown engine" hypothesis
fixes it: 21 of 24 held-out games are called unknown, while library test games are still
95% correct and only 1.6% are called unknown. A two-sided goodness-of-fit test alone
flagged only 25%. The unknown hypothesis is now part of the identifier.

## What this says

1. A hidden Stockfish configuration can be identified from its moves: from one game,
   61% (8-way) with realistic observer simulations, 78% from two games, and 97% when the
   opponent is deterministic and the game can be replayed.
2. Knowing the opponent improves prediction over a position-only model only a little in
   the realistic setting (log-loss yes, top-1 no). It improves it a lot when the opponent
   can be replayed. So the size of the gain depends on how reproducible the opponent is,
   and that has to be measured on time-limited and multi-thread opponents next.
3. The identifier must keep an "unknown" outcome: without it, the most confident answer
   was the wrong one.

Not yet tested: time-limited opponents (equal-time), Leela, Maia, Ethereal and our own
K0/D1 (from the league, E0), humans, opening behaviour (openings came from a book), and
whether the prediction improves our own play at equal nodes and equal time.
