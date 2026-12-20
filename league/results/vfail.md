# Why V loses whole games: V1 / V2 / V3 (2026-12-20, evaluation only)

These were predeclared in `league/ideas/VFAIL.md` (committed before any run), at the user's request at 22:19Z. All data comes from experiment 1's games (seeds 850001-2), so no new games were played. Commands: `python -m league diagnose --ours exp-v --vs exp-d0 --seeds 850001,850002 [--swap]` and `python -m league.vfail`. Raw data is in project files `chess-league/vfail/`.

## Verdict

V's failure signature is **on-policy evaluation error, with a measurable loss of coherence across related positions**. V judges positions it did not choose about as well as D1. But its search steers games into positions that its own evaluation overrates, and there its error is a third larger than D1's. Its evaluations are also less consistent across sibling positions, across a quiet move and across search depth. That is what alpha-beta punishes. The effects are small for any one move and large for a whole game.

| hypothesis | result |
|---|---|
| (a) position distribution | **supported.** On positions V itself steered to (V vs SF18 games), V's static error is 0.193 against D1's 0.148 in win probability (V − D1 = +0.05 [+0.04, +0.05]). On positions D0 steered to (D0 vs SF18), V is no worse: 0.158 vs 0.163 (−0.01 [−0.01, 0.00]). The intervals do not overlap. A follow-up on a fresh sample (seed 850005, not predeclared) gave the same gap: V +0.18 against D1 +0.13 on V-steered positions, and +0.15 against +0.16 on D0-steered ones. It also showed the error is almost all **overestimation**: 73% of V-steered positions are overrated by more than 0.05, and 0.3% underrated. This is the optimizer's curse: search picks the lines its evaluation overrates. V's fine-tune gave it more overrated lines to find. |
| (b) evaluation drift | **not supported.** Strategic drift (≥ 150 cp of slow loss over ≥ 8 own moves, no single move losing ≥ 100) appears in 14% [10, 19] of V's losses and 10% [6, 16] of D0's. |
| (c) search inconsistency | **supported, with small but consistent effects** (paired over the same 300 positions). V is worse than D1 on: sibling residual spread (D1 better on 176 parents, V on 124, p = 0.003); quiet-move transition consistency (median 39 vs 35 cp, D1 better on 124, V on 83, p = 0.005); depth-to-depth score jumps (22.0 vs 19.8 cp, D1 better on 189, V on 108, p < 0.001); and the gap between static and depth-12 score (92 vs 79 cp, p < 0.001). Best-move changes and sign flips across depths: no significant difference. |

## V1: what V's losses look like, with D1's losses against V as the control

These are the same games. 258 of them are V's losses or missed wins and 152 are D0's.

| | V's losses | D0's losses |
|---|---|---|
| tactical | 26% [21, 32] | 36% [29, 44] |
| positional | **56% [50, 62]** | **41% [34, 49]** |
| endgame | 22% [17, 28] | 28% [21, 35] |
| cause: search / evaluation | 70% / 22% | 73% / 20% |
| also time (equal-time games) | 31% [25, 36] | 20% [14, 27] |
| strategic drift | 14% [10, 19] | 10% [6, 16] |
| tactical blindness (turn ≥ 200 cp with a motif) | 7% [5, 11] | 14% [10, 21] |
| not reproduced by fresh search | 52% | 59% |

- V loses more by **positional** mistakes than D0 does: 56% against 41%, with intervals that just separate. It loses fewer by tactics.
- No motif recurs more in V's losses than in D0's, so there is **no sign of opponent exploitation**: hanging piece 21 vs 16, discovered attack 13 vs 10, fork 11 vs 12, pin 8 vs 8.

Divergences: in 3,000 sampled V moves, D1's fresh choice differs in 49%. Judged by SF18 at 20k nodes, V's divergent moves are **not worse on average**: −1 cp [−6, +4]. 19% are ≥ 50 cp worse and 19% are ≥ 50 cp better. They cost a little more in games V lost (+6 [−1, +13]) and less in games it won (−16 [−29, −4]). There is no phase or condition effect.

**V3 cross-play** on the 282 divergences where V's move is ≥ 50 cp worse:

| what prefers V's move there | share |
|---|---|
| V's own net | 51% |
| D1's net | 42% |
| V's own 2048-node search | 37% |
| D1's 2048-node search | 23% |

No clean "V believes something D1 doesn't" signature shows at single positions. The damage shows in where V's games go (finding (a)), not in individual choices.

## What it means

1. V's loss is a **trajectory** effect. Single-move tests, including U2, the divergence costs and the library tier, cannot see it. Only positions that V's own search selects expose it.
2. The mechanism is consistent with the optimizer's curse plus incoherence. Fine-tuning on a few hundred deep-search scores left V's evaluation roughly as accurate on average. But it became noisier between related positions, with more scatter among siblings and more depth jitter. Search then finds and follows the overrated branches.
3. **Design requirement**, which the user stated for the MoE and which applies to any new evaluator: report (i) on-policy error on positions the engine steers to itself, next to off-policy error, and (ii) sibling spread, transition consistency and depth stability, paired against the current champion. A candidate that is worse on these should not go to matches, whatever its isolated accuracy.

## Limits

- Static evaluation uses the raw net with SF18's material scaling and win-rate model, without optimism. Absolute errors are inflated, because both nets are optimistic against SF18 positions. All comparisons are paired on the same positions.
- The judge is SF18 at 20k nodes, with no second judge in V2/V3.
- The signed-error follow-up was not predeclared. It is reported as supporting evidence only.
