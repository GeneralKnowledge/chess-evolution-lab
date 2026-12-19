# Stockfish Challenger Lab

Stockfish as the opponent, not the permanent teacher. This is the match harness: it
plays our engines against a population of pinned Stockfish opponents on diverse,
paired, role-split openings, records every game, measures strength with 95%
confidence intervals in three competitions, turns losses into analysis input, and
decides promotion. Training, the loss analyser's deep re-search and evolution live
elsewhere in the chess lab; this harness feeds them and judges what they produce.

The end goal it measures: someone opens Stockfish, connects it to our engine, picks
the same time control, and our engine wins more often than it loses, against more
than one Stockfish version, setting and hardware budget.

## Setup (Linux, CPU only)

```bash
challenger/setup.sh                      # into $CHALLENGER_HOME (default ~/challenger-work)
cd challenger && python3 -m pytest -q tests
```

`setup.sh` downloads the official Stockfish release binaries (16, 16.1, 17, 17.1, 18;
nets embedded), checks each against the sha256 and `bench` signature pinned in
`lab.toml`, builds fastchess at a pinned commit, downloads three opening books
(sha256-checked) and builds the role-split opening pools. Nothing GPL-licensed from
Stockfish (binaries, nets) is ever committed.

Candidates (our engines) are UCI commands described in a TOML file; see
`candidates.example.toml`. Each declares its `node_unit`, so a node-limited match is
only played when both engines count nodes the same way.

## What is built

| Piece | Where | How |
|---|---|---|
| Opponent ladder | `lab.toml [ladder]`, `ladder.py` | 12 node-doubling rungs on SF 18 (128 to 256k nodes) plus full strength at 10+0.1; strength set by nodes/time, not `UCI_Elo` (allowed only as an off-chain weak variant, flagged as non-reproducible) |
| Robustness population | `[[ladder.variants]]` | SF 17.1, 17, 16.1, 16 at matched nodes, other hash, depth and movetime configurations |
| Calibration | `calibrate` | adjacent rungs play each other; gaps chain into an Elo scale (lowest rung = 0) with errors |
| Placement | `place --budget` | the candidate at a fixed budget plays several rungs; inverse-variance estimate on the ladder scale, 95% CI |
| Openings | `openings.py` | 3 independent books (UHO Lichess, noob 3 moves, 8 moves), positions keyed by FEN and split by salted hash into search/dev/dev_heldout/final (a position shared by two books gets the same role in both); seeded sampling, every opening played twice with colours reversed |
| Held-out protection | evolution-core `SeedPlan`, `Grant`, `AccessLog`, `FinalManifest` | dev_heldout and final openings only with a grant and a purpose, every access in a hash-chained log; final = frozen manifest, one use per candidate |
| Match records | `match.py` | per match: manifest (engine sha256, options, limits, openings sha256, fastchess command and commit, machine, code revision), openings.epd, games.pgn (evals, depth, nodes per move), pairs.jsonl, result.json |
| Statistics | `stats.py` | pentanomial Elo with 95% CI (pairs, not games), nElo, LOS; matches fastchess's numbers; paired Elo difference for candidate-vs-candidate |
| Competitions | `compete MODE` | A `equal_hardware`, B `equal_compute`, C `max_strength` (below) |
| Loss pipeline | `losses` | collects losses and missed wins, cheap triage of the turning point from the PGN evals, then runs the chess lab's loss analyser (`e1/pgnloss.py`) as an external command |
| Promotion | `promote` | beat the champion head to head (lower bound > 0) and pass the protected Stockfish benchmark: matched blocks, overall non-inferior, no protected opponent significantly worse (evolution-core rules) |

### The three competitions

- **A, equal hardware.** Same machine, same time control (10+0.1), same threads and
  hash, against SF 18, 17.1 and 16.1 at full strength. Refuses to oversubscribe the
  CPU (time-based games on an overloaded machine measure the scheduler).
- **B, equal compute.** Same single-thread budget for both engines: 16k nodes when
  the candidate counts nodes like Stockfish, otherwise equal time per move scaled by
  this machine's speed against a 1.0 M nps reference (`sf_18 bench`), so results
  transfer between machines. Opponents: SF 18, 17.1, 16.1.
- **C, maximum strength.** Each engine in its strongest declared configuration
  (`strongest` in the candidate file; SF with 4 threads, 256 MB, 60+0.6). Resources
  differ and are recorded. Needs a machine with at least 5 CPUs.

A "beats Stockfish" claim needs the 95% lower bound above zero in every
(opponent, opening set) cell, measured on the final role. The report says so in one
line and never claims it from search or dev openings.

## Commands

```bash
cd challenger
python3 -m challenger verify                           # sha256 + bench of every pinned SF
python3 -m challenger calibrate --pairs 100            # ladder scale (search openings)
python3 -m challenger place --candidates C.toml --candidate X --budget nodes=4000 --pairs 50
python3 -m challenger match --candidates C.toml --candidate X --opponent n16k --pairs 100
python3 -m challenger compete equal_compute --candidates C.toml --candidate X --pairs 100
python3 -m challenger losses $CHALLENGER_HOME/runs/compete/X-* --out losses/X \
    --analyser 'cd $CHESSLAB/experiments/chesslab && python3 e1/pgnloss.py --pgn {pgn} --cand {cand} ... --out {out}/loss.json'
python3 -m challenger promote --h2h RUNS --champion-bench RUNS --challenger-bench RUNS
python3 -m challenger freeze-final --name final-v1 --seeds 900001 900002
python3 -m challenger compete equal_hardware ... --role final --purpose "confirm X"
```

`--role dev_heldout` or `final` needs `--purpose`; the access is logged in
`$CHALLENGER_HOME/access.jsonl`.

## Loss analysis

`losses` writes `losses.jsonl` (one record per lost game or missed win: opponent,
opening, colours, a turning-point ply and the FEN before it, both engines' evals there,
and a hint: `eval_disagreement`, `already_worse` or `unclear`) and `losses.pgn`. The
triage uses only the engines' own PGN evals, so it is a pointer, not a verdict.
The analyser does the real work: deeper search on every ply with a judge engine,
tablebases where they apply, and flags (search, ranking, missed tactic, defence,
conversion, eval error). Its current CLI is E1-specific (it compares against the
original small net); for our own engines the comparison engine needs to become
pluggable. Only verified analyser output should become training targets.

## Smoke runs (harness checks only, not results)

On the 4-vCPU cloud box with SF 17 as a stand-in candidate:
calibration of the lowest rungs (30 pairs per gap) gave gaps of +147, +176, +223,
+313 and +313 Elo from 128 to 4000 nodes; placing SF 17 at a fixed 1000 nodes on
three rungs gave consistent per-rung estimates (470, 413, 423) and 442 [327, 557] on
the ladder scale. These only show the pipeline works; sample sizes are tiny.

## Not built yet

- Our own engines (the dense evaluator, CIA MoE, search guidance): until they exist the
  harness runs stand-ins.
- Targeted dataset generation from analysed losses, training, and evolution of
  candidates (chess lab tracks N1/CIA/RL1). The harness supplies their inputs and
  their promotion gate.
- A pluggable comparison engine for the loss analyser.
- Opponent pool scheduling for continuous play (which opponent and openings next).
