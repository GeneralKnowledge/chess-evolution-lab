# Library growth run, 2026-12-20 (E0 games, E1 diagnosis, E3 ideas/1)

The user chose this run at 12:59Z ("grow the library first"). It adds 8 fresh seeds to grow the Chess Ideas Library before any training. The library is still contract `ideas/1` and nothing in that contract changed.

## Games (seeds 830004-830011, sets uho/noob3/eight, 10 pairs per cell)

These are 108 cells, 2,160 games in total. Every engine runs with 1 thread, and under equal time every engine has a 10 ms move overhead.

| a | b | condition | level | score (a) | Elo for a [95%] | a as white / as black (W-D-L) | b nodes/move (median) |
|---|---|---|---|---|---|---|---|
| d1-small | ethereal14 | equal_nodes | n2048 | 346/480 | +165 [+134, +198] | 170-21-49 / 150-31-59 | 1381 |
| d1-small | maia1900 | equal_nodes | n256 | 6/480 | -759 [-1032, -656] | 1-2-237 / 3-2-235 | 248 (Lc0 visits; node units differ) |
| d1-small | sf16 | equal_nodes | n2048 | 37/480 | -431 [-492, -384] | 12-14-214 / 13-10-217 | 2049 |
| d1-small | sf18 | equal_nodes | n2048 | 28.5/480 | -480 [-545, -431] | 6-17-217 / 7-14-219 | 2049 |
| d1-small | sf18 | equal_time | tc5+0.05 | 19.5/240 | -421 [-479, -376] | 1-25-94 / 0-12-108 | 72123 |

The equal-time minus equal-node gap vs SF18 is +59 [-18, +135], so it is not significant.

Replication:
- The Maia result replicates. Maia-1900 at 256 visits scores 6/480 against D1 at 256 nodes, after 0.5/120 on seeds 830002-3. Node units differ (tree visits vs alpha-beta nodes), so this says Maia's policy plus 256 visits beats D1's 256-node search. It does not say Maia is stronger at equal compute: under equal time D1 scored 120/120 on 830002-3.
- The Ethereal and SF18 results agree with the fresh run (+158 and -545 at n2048).

## Diagnosis (E1, judge SF18 20k nodes, verifier SF17.1 20k nodes)

There are 1,713 lost games or missed wins. All 1,713 have a turning move, and 1,506 of them were verified by the second judge.

- What went wrong: tactical 30%, positional 62%, endgame 9%.
- Why:
  - search 78% [76, 80]
  - evaluation 20% [18, 22]
  - unclear 2%
  - also time 10%, opponent modelling 16%
- Search signals:
  - D1 finds the better move when it is forced at 1x budget in 36% of cases, and at 4x in 52%.
  - The position is unstable in 32% of cases, and the horizon applies in 22%.
- A fresh search at the match budget does not reproduce 58% of turning moves, because they depend on game history.

Compared with the quick run (search 70% / evaluation 28%), the search share is higher here. This run used a 20k-node judge, not 50k, and has more Maia games, so the two figures are not directly comparable.

## Library (ideas/1)

The growth file holds 3,313 records: 1,661 our_turn and 1,652 opponent_choice, with at most 1 opponent choice per game. The quick file holds 930 records. Splits were re-assigned over the union with `ideas.merge`. The quick file's 930 records kept exactly the splits they had before (634 train / 296 heldout).

| | all | train | heldout |
|---|---|---|---|
| records | 4,243 | 3,308 | 935 |
| groups | 235 | 189 | 46 |
| labels (A/B) | 2,066 | 1,634 | 432 |
| evaluation | 711 | 555 | 156 |
| search_selection | 774 | 625 | 149 |
| search_budget | 581 | 454 | 127 |

- Largest groups hold 293 and 202 records. No group dominates the held-out set.
- Confidence:
  - all records: A 2,027, B 162, C 1,172, R 882.
  - opponent choices: A 566, B 82, C 899, R 779.
  - Only 28% of opponent choices were confirmed better by the independent deep checks, so most opponent moves are not lessons.
- Label sources:
  - our_turn A/B: 1,521.
  - opponent_choice A/B: 545.
  - By condition: equal_nodes 1,961, equal_time 89, native 16.
  - By opponent family: Stockfish 1,144, Maia 739, Ethereal 148, Lc0 35. Lc0 is CPU-constrained, from the quick run only.
- What D1 did with the better move, among labels:
  - considered and rejected: 1,150, split into search_selection 498, search_budget 337 and evaluation 315.
  - not considered: 916, split into evaluation 396, search_selection 276 and search_budget 244.
- Exact replay of D1's game move: 1,709 of 1,709 replayable our_turn records. The other 208 come from equal-time games, which have no exact replay.

The held-out set has 46 groups and 432 labels. It is enough to measure the training arms, but per-lesson held-out counts are still only 127-156. A per-lesson effect smaller than about 0.1 in accuracy will not be resolvable.

## Files

These are in the project files (not committed; they hold Stockfish search output and game records):
- `chess-league/grow-2026-12-20/`: index, runs tarball, standings, diagnosis json/md.
- `chess-league/ideas-v1/`: `ideas-v1-grow.jsonl`, the merged `ideas-v1-all.jsonl` and its `ideas-v1-all.summary.json`.

## Commands

```
S=830004,...,830011
python -m league play --ours d1-small --vs sf18,sf16,ethereal14 --conditions equal_nodes --nodes 2048 --sets uho,noob3,eight --seeds $S --pairs 10
python -m league play --ours d1-small --vs maia1900 --conditions equal_nodes --nodes 256 --sets uho,noob3,eight --seeds $S --pairs 10
python -m league play --ours d1-small --vs sf18 --conditions equal_time --tc 5+0.05 --sets uho,noob3,eight --seeds 830004,830005,830006,830007 --pairs 10
python -m league diagnose --ours d1-small --seeds $S --out d1-grow.json --judge sf_18:nodes=20000 --verify sf_17.1:nodes=20000 --workers 4
python -m league ideas --diagnosis d1-grow.json --out ideas-v1-grow.jsonl --opponent-choices 1 --workers 4
python -c "from league import ideas; ideas.merge(['ideas-v1-quick.jsonl','ideas-v1-grow.jsonl'],'ideas-v1-all.jsonl')"
```

Wall clock, 4 vCPU:
- games: 50 min
- diagnosis: 55 min
- library build: 2 h 20 min, of which about 25 min was building tasks and the rest was deep verification at about 2 s per position.
