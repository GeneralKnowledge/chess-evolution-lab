# Chess Opponent Intelligence (league stage E2)

Can we tell *which* engine configuration we are playing from its moves alone, and predict
its next move better than a model that only looks at the position?

This is stage E2 of the engine-league programme (E0 league, E1 loss classification,
E2 fingerprinting and prediction, E3 ideas library, E4 apply, E5 fresh-seed proof).
The code here is the first experiment; it will later read the league's match records
instead of generating its own games.

## Rules

* **No privileged information.** The observer sees the board, the move history and
  (as a separately reported side signal) time per move. It never reads the opponent's
  process, hash, evaluation or options. It may run its *own* copies of candidate
  engines on the observed positions ("simulators"), which is what a real opponent
  modeller can do.
* **Probabilities, not verdicts.** Identification is a tempered Bayesian posterior, the
  temperature is calibrated on held-back games, and opponents outside the library are
  meant to be flagged as unknown rather than confidently mislabelled.
* **Prediction is not identity.** Each opponent's move distribution is learned from its
  actual decisions; no model assumes an engine always plays its top move.
* **Split by whole game.** Fit / calibration / test games never share a game.

## Pipeline

| Step | Module | What |
|---|---|---|
| Library | `configs.py` | Named opponents (engine, version, UCI options, node limit), held-out opponents, sparring partner, simulators, reference budgets |
| Collect | `collect.py` | Each hidden opponent plays the sparring partner from seeded UHO openings, alternating colours; records every opponent move with history and time |
| Observe | `features.py` | Observer analysis per observed move: Stockfish 18 MultiPV 8 at 1k / 16k / 128k nodes, plus each simulator's move (fresh hash) |
| Model | `model.py` | Conditional logit over legal moves per opponent (cp loss, best/unlisted flags per budget, simulator agreement, style flags); pooled model = position-only baseline; tempered posterior |
| League import | `league_import.py` | Engine-league match records (fastchess PGN + manifests) to O1 games: board, moves and time only |
| Experiment | `experiment.py` | Identification after 1..all moves, two-game identification, confusion, out-of-library flag; prediction top-1 / top-3 / log-loss for SF-top-move, position-only, online fingerprint (posterior from earlier moves in the same game), oracle identity; paired bootstrap by game |

## Run

```bash
challenger/setup.sh                       # pinned Stockfish binaries + books in $CHALLENGER_HOME
export CHESSBOT_HOME=/path/to/ChessBot     # for the chessbot-grit opponent (pip install pydantic-settings)
python -m opponent.collect --out runs/o1 --games 24 --seed 830001
python -m opponent.features --run runs/o1
python -m opponent.experiment --run runs/o1 --sims fresh       # or none / stateful (after features --stateful)

# League records instead of own games:
python -m opponent.league_import --runs LEAGUE/runs --index LEAGUE/index.jsonl --out runs/o1-league
python -m opponent.features --run runs/o1-league
python -m opponent.experiment --run runs/o1-league --library auto
```

Results: [run 1](../results/opponent-o1/README.md) (hidden Stockfish configs + Grit),
[run 2](../results/opponent-o1-league/README.md) (league clock games).

Run 1 (24 games x 9 opponents, 4 cloud vCPU): collection ~10 min, observer analysis
~0.7 s per observed move single-threaded.

## Known limits of the first experiment

* Opponents are node-limited, so time per move trivially leaks the node budget; timing
  is reported only as a side result. Equal-time opponents (movetime) come next.
* Openings come from a book, so opening behaviour is not part of the fingerprint yet.
* Only Stockfish configurations and ChessBot's Grit are in the library; Leela, Maia,
  Ethereal and our own K0 / D1 / challengers come from the league (E0).
* Opponent-aware search (using the prediction inside our own search, compared with
  ordinary search at equal nodes and equal time) is the next stage, not part of this run.
