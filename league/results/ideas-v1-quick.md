# Chess Ideas Library, first build (ideas/1, 2026-12-20)

Source: E1 diagnosis of D1's 268 losses and missed wins in the quick run (seed 830001).
Positions: 256 D1 turning moves plus 674 opponent choices (opponent moves that D1 would not
have played, in the 12 plies before D1's turning move). Deep engine: Stockfish 18, 1M nodes.
Confirmers: Stockfish 17.1 (500k nodes) and Ethereal 14 (1M nodes). Records:
/mnt/project-files/chess-league/ideas-v1/ideas-v1-quick.jsonl

| | D1 turning moves | opponent choices | all |
|---|---|---|---|
| A confirmed | 188 | 140 | 328 |
| B likely | 13 | 22 | 35 |
| C ambiguous (kept, never a label) | 39 | 264 | 303 |
| R rejected | 16 | 248 | 264 |

- **Opponent moves are not automatically good.** Only 24% of opponent choices (162/674)
  were confirmed better than D1's own move. For 37%, the deep engine or a confirmer
  preferred D1's move. The confirmation rule mattered.
- **Labels: 339.** By lesson: evaluation 131 (39%), search_selection 127 (37%),
  search_budget 81 (24%). By kind of position: positional 261, tactical 81, endgame 17,
  mixed 4 (A and B records).
- **Found but rejected, or never found.** Among labels, in 187 D1 had the move in its top 4
  and ranked it lower (`considered_rejected`). In 152 the move was not in its top 4
  (`not_considered`). The two are kept apart.
- **E1 and E3 agree on 87% of confirmed turning moves** (search vs evaluation). In 23
  cases, E1's "search" became "evaluation" here, because D1 still prefers its own move at
  4x with MultiPV.
- **Replay.** D1's game moves were reproduced exactly by replaying the game history at the
  match budget: 221 of 221 node-limited turning moves. The 35 clock-game turns use an
  approximate replay at the median node count.
- **Split.** All positions came from one seed's 24 openings. Grouping by game, opening,
  position and pawn structure leaves only 10 groups: 296 held-out and 634 train records
  (labels 109 held out, 230 train). A useful clean evaluation set needs many more openings,
  which means more seeds.
