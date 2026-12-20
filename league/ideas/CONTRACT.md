# Chess Ideas Library: data contract `ideas/1` (frozen)

The library stores **evidence about positions and decisions**, not a list of correct moves.
This contract is frozen. A change to a field, threshold or rule means a new schema version
(`ideas/2`), and records of different versions are never mixed in one training or
evaluation set.

## Record (one JSON object per line)

| field | contents | purpose |
|---|---|---|
| `schema` | `"ideas/1"` | version |
| `id` | sha256 of position key, game id, ply and kind (20 hex) | stable identity |
| `kind` | `our_turn` (a turning move from E1: our move vs the judge's) or `opponent_choice` (an opponent move that our engine would not have played, from the 12 plies before our turning move) | what is being investigated |
| `position` | `fen`, `fen_key` (board, side, castling, en passant), `side_to_move`, `phase` (by material), `pieces`, `signature` (pawn structure + material, for near-duplicates) | exact board state |
| `provenance` | league run, round, `game_id`, `opening` (book start position key), our engine, opponent id and family, condition (equal_nodes / equal_time / native), opening set, seed, role, game result, `replay` (`exact` for node-limited single-thread games, else `approx`) | where it came from |
| `ply` | ply index in the game | |
| `moves` | `ours` (our move, or our engine's choice for an opponent position), `investigated` (the move being tested), `opponent_played` | the decision |
| `analysis.deep` | Stockfish 18, 1M nodes per child position, fresh hash: score after each move, `margin` (investigated minus ours, cp), `es_margin` (in expected score), principal variations, MultiPV 4 of the position | deep-search result |
| `analysis.confirm:<engine>` | the same two scores from Stockfish 17.1 (500k nodes; different nets, shared lineage) and Ethereal 14 (1M nodes; independent architecture, hand-crafted evaluation) | independent confirmation, disagreement kept |
| `analysis.tablebase` | exact WDL after each move, when in range and Syzygy is given | ground truth where it exists |
| every `engine` entry | command, options, limit | search settings |
| `d1` | our engine on this position: `replay` (re-played through the game's history in one process at its match budget; did it reproduce the game move?), MultiPV 4 at 1x and 4x, scores with each move forced at 1x and 4x, `status`, `lesson` | what our engine knew |
| `e1` | the E1 diagnosis for `our_turn` records | link to the loss analysis |
| `classification` | `what` (tactical / positional / endgame / mixed), `why` (search / evaluation / none), `lesson` | |
| `confidence`, `reasons` | below | strength of the evidence |
| `label` | only for confidence A or B with something to learn: `best_move`, `over`, `deep_margin`, `lesson` | the only field a trainer may use as a target |
| `split`, `group` | below | leakage control |

## Our engine's response (`d1.status`, `d1.lesson`)

These two separate "failed to find the move" from "found the move but rejected it".

- `status`
  - `found`: our engine plays the investigated move.
  - `considered_rejected`: the move is in its MultiPV top 4 at its own budget, but it ranks the move lower.
  - `not_considered`: the move is not in its top 4.
- `lesson`
  - `search_selection`: when shown both moves at its own budget, it scores the investigated move at least 30 cp higher. It knows better but didn't pick the move (ordering, pruning, selection).
  - `search_budget`: it finds the move, or prefers it when shown, only at 4x budget.
  - `evaluation`: even at 4x, and even when shown the move, it still prefers its own move.
  - `none`: it already plays the move.

## Confidence

The thresholds are frozen with `ideas/1`.

- **A, confirmed.** A tablebase says the investigated move is better. Otherwise, all of these hold:
  - the deep margin is at least 50 cp and at least 0.04 in expected score;
  - every confirmer prefers the investigated move by at least 30 cp.
- **B, likely.** The deep margin passes as for A, at least one confirmer agrees, and no confirmer prefers our move by more than 10 cp.
- **C, ambiguous.** Kept, but never a label. Either the deep margin is positive but under the thresholds, or the confirmers disagree.
- **R, rejected.** Kept with its reasons.

The expected-score map is `1 / (1 + exp(-cp/120))`. A 50 cp gap at +650 is therefore not a label.

Rejection and caution reasons:
- `deep_prefers_ours`: the opponent's or judge's move is not better on deep search.
- `already_decided`: both moves leave the position at 600 cp or more the same way.
- `margin_too_small`: the gap is real but too small to teach.
- `confirmer_prefers_ours`: a confirmer prefers our move.
- `confirmers_disagree`
- `tablebase_not_better`
- `no_comparison_move`

The rules guard against three things:
- **Engine agreement is not truth.** Two engines can share a bias. Stockfish 17.1 and 18 share a lineage, so Ethereal, an independent architecture, is the second confirmer. Every margin and every engine's settings are kept, so a record can be re-judged later with stronger tools.
- **Tiny differences are not labels.** Ambiguous positions are kept as C. They are useful for measuring calibration, never as targets.
- **An opponent's move is never a label because the opponent played it.** An `opponent_choice` record needs the same confirmation as any other.

## Splits (leakage control)

Records are joined into groups that must never be split. Two records share a group if they have the same game, the same opening (book start position), the same exact position, or the same pawn structure and material signature. Each whole group is assigned by a salted hash (`ideas-v1`) to:

- `heldout` (20%): the clean evaluation set. It is never trained on, never used to tune thresholds, and reported separately.
- `train`

Positions are never split one by one. Out-of-source checks, such as holding out every record from one opponent family, are done at evaluation time by filtering on `provenance.opponent_family`. They never change a record's split.
