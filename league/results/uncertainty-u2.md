# Uncertainty diagnostic U2 (2026-12-20, evaluation only, unanchored positions)

Predeclared in `league/ideas/UNCERTAINTY.md` (U2 section, ef41b29), which the user approved at 21:43Z. 100 games of SF16 vs Ethereal 14 at 2048 nodes gave 991 positions. In each, Ethereal at 200k nodes (MultiPV 2) chose the two candidate moves, A and B. Each move was scored by SF18 at 1M nodes (deep), SF18 at 20k (shallow), SF17.1 at 500k and Ethereal at 1M. Each model searched at 2048 nodes with a fresh hash. Moves the models chose outside the pair were also deep-scored: 923 of them. Run: `python -m league.uncertainty2`. Raw data is in project files `chess-league/u2/`.

No model chose these positions or the pair, so K0, D1 and V start on equal footing.

## By category

better = plays the deep-better move of the pair, counted only where |m| ≥ 30. worse = plays the other move of the pair. in pair = plays A or B. regret = cp lost against the best of the pair and the model's own move, by deep SF18. sign = the model's forced-search margin has the same sign as the deep margin.

| category | n | K0 better / worse / regret / sign | D1 better / worse / regret / sign | V better / worse / regret / sign |
|---|---|---|---|---|
| engine_uncertain | 232 | 30% [20%, 42%] / 33% / 32 / 58% | 31% [22%, 43%] / 28% / 28 / 50% | 33% [23%, 45%] / 24% / 26 / 51% |
| reversal | 32 | 22% [11%, 39%] / 25% / 54 / 44% | 41% [26%, 58%] / 19% / 25 / 47% | 31% [18%, 49%] / 28% / 40 / 50% |
| near_equivalent | 210 | in pair 49% / regret 21 | in pair 54% / regret 19 | in pair 50% / regret 17 |
| inferior | 362 | 64% [58%, 68%] / 11% / 38 / 84% | 66% [60%, 70%] / 10% / 36 / 84% | 66% [61%, 71%] / 9% / 31 / 83% |
| clearly_superior | 6 | 50% [19%, 81%] / 0% / 55 / 83% | 67% [30%, 90%] / 0% / 20 / 83% | 67% [30%, 90%] / 0% / 24 / 83% |
| search_dependent | 27 | 33% [19%, 52%] / 18% / 49 / 65% | 30% [16%, 48%] / 11% / 86 / 70% | 18% [8%, 37%] / 18% / 56 / 70% |
| moderate | 38 | 32% [19%, 48%] / 13% / 49 / 58% | 37% [23%, 53%] / 18% / 35 / 64% | 34% [21%, 50%] / 16% / 61 / 74% |
| unclassified | 84 | in pair 52% / regret 22 | in pair 60% / regret 24 | in pair 60% / regret 22 |
| all | 991 | 53% [49%, 57%] / 15% / 33 / 75% | 56% [52%, 60%] / 14% / 30 / 76% | 55% [51%, 59%] / 13% / 28 / 76% |

## Reliability at equal deep margin

| deep margin |m| and evidence | n | K0 better | D1 better | V better |
|---|---|---|---|---|
| 30..100 reliable | 248 | 47% [41%, 53%] | 50% [43%, 56%] | 47% [41%, 53%] |
| 30..100 unreliable | 88 | 26% [18%, 36%] | 35% [26%, 46%] | 33% [24%, 43%] |
| 100.. reliable | 185 | 75% [68%, 80%] | 76% [69%, 81%] | 78% [72%, 84%] |
| 100.. unreliable | 11 | 36% [15%, 65%] | 27% [10%, 57%] | 27% [10%, 57%] |

## Paired comparisons (same positions)

| pair | plays better: only first / only second (McNemar p) | lower regret: first / second (sign test p) |
|---|---|---|
| K0 vs D1 | 53 / 69 (0.1742) | 190 / 250 (0.0049) |
| K0 vs V | 50 / 62 (0.2986) | 197 / 244 (0.0284) |
| D1 vs V | 53 / 49 (0.7666) | 212 / 198 (0.5209) |

## Findings

1. **Big-net static targets give D1 better single decisions than K0.** On the same positions, D1 has the lower regret 250 times and K0 190 times (sign test p = 0.005). Mean regret is 30 vs 33 cp. Picking the better move of the pair is in the same direction but not significant (69 vs 53, p = 0.17). This is the first measurement of the big-net benefit that is not anchored, and it agrees with the +54 Elo of D1 over K0.
2. **V's single decisions are not worse than D1's here.** V's regret is 28 cp against D1's 30. V has the lower regret 198 times and D1 212 times (p = 0.52). It picks the better move only for V 49 times and only for D1 53 times (p = 0.77). V also beats K0 on regret (p = 0.03). Yet V lost 53-100 Elo to D0. **V's loss does not show as worse one-move decisions on positions that neutral engines reach.** It must come from somewhere else. Candidates are the positions V steers its own games into, an evaluation bias that compounds over a game, or V's interaction with search: alpha-beta needs consistent evals across sibling positions, not just more accurate ones in isolation.
3. **No model shows the 'knowing when' ability, and none differs from the others.** At a deep margin of 30-100 cp, all three play the deep-better move about 47-50% of the time when the evidence is reliable and 26-35% when it is not. That drop is shared by all three models. It reflects the labels being uncertain, not a model holding back. Searching on its own, none of them can see whether stronger engines agree.
4. **Even here, U1's pattern holds.** On near-equivalent and engine-uncertain positions, every model plays one of the two candidates only about half the time. That is normal: several moves are fine. The regret there is small, 17-32 cp.

## What this changes

- The question of why big-net targets help now has a first answer: D1 makes better single decisions than K0 on independent positions. The size is small but significant.
- The question of why deep-search targets hurt is **not** answered by single decisions, because V matches D1 there. The next diagnostic should look where V's games go wrong: run the E1 diagnosis over the experiment-1 games of V vs D0 (already played, no new games). It should also measure the consistency of V's evaluations (sibling positions, eval drift along a game) against D1's. Both are evaluation only.
