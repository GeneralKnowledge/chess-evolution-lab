# O1 run 2: engine league clock games (equal time)

Source: the engine league's first quick run (`chess-league/quick-2026-12-20` in project
files, branch `claude/project-thread-vvhlf3`), condition `equal_time` (tc 5.76+0.058,
Threads=1, cloud CPU). Imported with `opponent.league_import`: each game gives two
observed sides; only board, moves and time per move are kept (the engines' eval / depth /
node comments are dropped). 24 game-sides per engine, sampled with seed 840001; split
12 fit / 4 calibrate / 8 test per engine. 10,653 observed moves. Observer: same as run 1
(Stockfish 18 MultiPV at 1k/16k/128k + the five Stockfish simulators, fresh hash). No
replay variant: clock games can't be replayed exactly.

Engines (8): Stockfish 18, Stockfish 16, Ethereal 14, Lc0 0.32.1 (T1-256x10, BLAS on one
CPU thread: only 1-3 playouts per move at this clock, so close to its raw policy),
Maia 1100, Maia 1900, and our K0 and D1 (SF18 search, small net forced).

**Caveat (from the league thread, 11:54Z):** these quick-run clock games used each
engine's default move overhead (Lc0 200 ms, Ethereal 300 ms, Stockfish 10 ms), which ate
most of the 0.05 s increment. Lc0 searched a median of 1 visit per move (policy-only) and
Ethereal searched less than it would with equal overhead. Treat the Lc0, Maia and
Ethereal results here as unequal-overhead. Later league runs set 10 ms for every engine.

## Identification from one game

| Grouping | classes | chance | analysis only | + fresh simulators |
|---|---|---|---|---|
| Search type (alpha-beta vs neural MCTS) | 2 | 50% | 91% | **95%** |
| Family (Stockfish / Ethereal / Lc0 / Maia / ours) | 5 | 20% | 45% | 61% |
| Exact engine | 8 | 12.5% | 25% | 33% |
| Exact engine, two games | 8 | 12.5% | 25% | 41% |

Adding time per move: 36% exact (all engines used the same clock and similar time
management, so time says little here).

Confusions are within groups: Maia 1100 vs 1900 vs Lc0; SF 16 vs SF 18 vs D1 vs K0 vs
Ethereal. The background "unknown" hypothesis called 11% of library games unknown.

## How reproducible are clock engines?

Share of each engine's moves that our own fresh-hash Stockfish 18 at 128k nodes plays:
SF 18 72.9%, SF 16 70.7%, D1 62.2%, K0 61.9%, Ethereal 55.3%, Lc0 48.2%, Maia 1900 43.3%,
Maia 1100 39.9%. A version-matched simulator is no better than SF 18 at 128k
(SF 16's own simulator: 62.8%), so under a clock the moves carry little version-specific
signature: the depth reached per move varies with the clock and the machine.

## Next-move prediction (64 test game-sides, 3,425 positions)

| Predictor | top-1 | top-3 | log-loss |
|---|---|---|---|
| Stockfish 18 top move at 128k | 54.5% | 60.9% | 3.17 |
| Position-only model | 61.1% | 84.7% | 1.26 |
| Online fingerprint | 61.6% | 85.5% | 1.22 |
| Oracle identity | 61.7% | 85.1% | 1.24 |

Online minus position-only: top-1 +0.6 points (95% CI -0.2 to +1.3), log-loss 0.046 nats
better (0.033 to 0.059).

## What this says

* Telling **what kind** of engine we face is easy: alpha-beta vs neural from one clock
  game 95%, and the family 61%.
* Telling **which exact** engine on a clock is hard (33% from one game, 41% from two).
* Knowing who it is doesn't help predict its next move much beyond a good position-only
  model (+0.6 points, not significant). Run 1's large gain came only from replaying
  deterministic engines.
* So the next prediction gain has to come from better per-family move models (for
  example Maia's own policy as a simulator for human-like engines, Lc0's policy for
  Lc0), not from identification. The league is a better source for those than
  hand-made configs.
