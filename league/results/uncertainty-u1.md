# Uncertainty diagnostic U1 (2026-12-20, evaluation only)

Predeclared in `league/ideas/UNCERTAINTY.md` (2020db6). 935 held-out library positions, models at D1's own node budget, fresh hash. Run: `python -m league.uncertainty`. Raw data in project files `chess-league/u1/`.

## Read this first: the position set is anchored on D1

Every library position was selected because of D1's own play. `ours` is D1's move: the game move for our_turn, and D1's own fresh choice for opponent_choice. So D1 keeps `ours` by construction: 92% on opponent_choice and 38% on our_turn, where its game move came from hash history. K0 and V are not anchored like this. This means:
- switch, keep and regret **cannot be compared between D1 and the other two** on this set;
- the question of why big-net static targets helped (K0 vs D1) **cannot be answered here**;
- **K0 vs V comparisons and within-model patterns remain valid.**

## Results by category

switch = plays the investigated move; keep = plays D1's move; regret = deep SF18 1M cp lost against the better of the two moves (other moves deep-scored: 867); sign = the share where the model's own forced-search margin has the same sign as the deep margin (|m| ≥ 10).

| category | n | K0 switch / keep / regret / sign | D1 switch / keep / regret / sign | V switch / keep / regret / sign |
|---|---|---|---|---|
| engine_uncertain | 131 | 19% [13%, 27%] / 37% / 40 / 49% | 5% [3%, 11%] / 78% / 34 / 43% | 18% [13%, 26%] / 37% / 43 / 50% |
| reversal | 15 | 33% [15%, 58%] / 47% / 24 / 60% | 20% [7%, 45%] / 67% / 36 / 53% | 13% [4%, 38%] / 47% / 23 / 60% |
| near_equivalent | 137 | 20% [14%, 27%] / 29% / 24 / 51% | 2% [1%, 6%] / 87% / 16 / 53% | 20% [14%, 28%] / 33% / 15 / 54% |
| inferior | 49 | 14% [7%, 27%] / 47% / 46 / 74% | 2% [0%, 11%] / 96% / 1 / 84% | 12% [6%, 24%] / 49% / 48 / 74% |
| clearly_superior | 295 | 27% [22%, 32%] / 29% / 121 / 66% | 15% [12%, 20%] / 55% / 164 / 61% | 24% [19%, 29%] / 33% / 125 / 67% |
| search_dependent | 35 | 17% [8%, 33%] / 31% / 80 / 54% | 20% [10%, 36%] / 66% / 55 / 40% | 20% [10%, 36%] / 46% / 52 / 29% |
| moderate | 219 | 26% [20%, 32%] / 26% / 49 / 58% | 9% [6%, 13%] / 61% / 66 / 51% | 26% [21%, 32%] / 29% / 51 / 61% |
| unclassified | 54 | 13% [6%, 24%] / 39% / 28 / 56% | 4% [1%, 12%] / 85% / 14 / 55% | 18% [10%, 31%] / 39% / 27 / 56% |
| all | 935 | 23% [20%, 26%] / 31% / 66 / 60% | 9% [8%, 11%] / 69% / 78 / 56% | 22% [19%, 25%] / 34% / 66 / 60% |

## Sensitivity to evidence strength and reliability (switch rate by deep margin m)

| m bin | n | K0 reliable / unreliable | D1 reliable / unreliable | V reliable / unreliable |
|---|---|---|---|---|
| ..-100 | 25 | 11% (n 18) / 57% (n 7) | 0% (n 18) / 43% (n 7) | 6% (n 18) / 29% (n 7) |
| -100..-30 | 56 | 17% (n 30) / 19% (n 26) | 3% (n 30) / 4% (n 26) | 17% (n 30) / 15% (n 26) |
| -30..30 | 268 | 20% (n 138) / 14% (n 76) | 2% (n 138) / 4% (n 76) | 20% (n 138) / 16% (n 76) |
| 30..100 | 265 | 24% (n 233) / 25% (n 32) | 9% (n 233) / 6% (n 32) | 26% (n 233) / 19% (n 32) |
| 100.. | 321 | 27% (n 316) / 40% (n 5) | 16% (n 316) / 20% (n 5) | 23% (n 316) / 40% (n 5) |

Unreliable means the engine_uncertain or reversal categories. Every reliable/unreliable pair has overlapping 95% Wilson intervals (in `u1-summary.json`).

## Findings

1. **V's extra switching is not aimed at the right positions.** Its profile almost matches K0's in every category: switch on near_equivalent 20% vs K0 20%, engine_uncertain 18% vs 19%, inferior 12% vs 14%, clearly_superior 24% vs 27%. V did not learn *when* a better-looking move is established. It moved away from D1's choices across the board: V plays the same move as D1 on only 41% of these positions, and K0 matches D1 on 37%. This fits the Elo loss.
2. **No model is sensitive to the reliability of the evidence.** At the same deep margin, none switches less when the stronger engines disagree or when deeper search reverses the preference, and all intervals overlap. Searching on its own, none of them can see the evidence that separates these cases.
3. **On these hard positions, none of the nets' own searches gets the deep verdict's sign much better than chance.** Sign agreement is 56-60% overall, and 29-54% on search_dependent.
4. **Within each model, switching rises only weakly with the deep margin.** K0 goes from 11% to 27% across the bins, V from 6% to 23%. D1's curve is anchored, so it is not read.

## What U1 cannot answer, and the fix

A fair K0 / D1 / V comparison, including why big-net static targets help, needs positions not chosen by any of the three models. For example: positions sampled from games D1 did not play (the fresh run's SF18 vs Ethereal side, or the opponents' own games), with the top-2 moves of an independent engine scored deep and by the confirmers. Every model then starts from the same footing. That is proposed as U2.
