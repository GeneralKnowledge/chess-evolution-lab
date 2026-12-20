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
only played when both engines count nodes the same way. A candidate can set
environment variables (`env = { CHESSLAB_NET = "small" }`). These are applied through a
wrapper script in the run directory and recorded in the manifest, with the sha256 of
every net file named in its options.

`candidates.challenger.toml` holds the first challenger's four candidates:
- **K0 small:** the chess lab's patched SF18 with the original small net forced
  everywhere.
- **D1 small:** the same engine with D1. This is the frozen champion.
- **D1 drop-in:** the official SF18 binary with D1 in the small-net slot.
- **Stock SF18.**

"Small" and "drop-in" answer different questions and are reported separately.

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
| Loss triage | `losses` | collects losses and missed wins, cheap triage of the turning point from the PGN evals; can also run any external analyser (e.g. the chess lab's `e1/pgnloss.py`) |
| Loss analysis | `analyse` | engine-agnostic port of `e1/pgnloss.py`: pluggable judge, second judge for verification, optional Syzygy, comparison engine (default: the match opponent) and a deeper replay of the candidate; all engines rebuilt from the run manifests |
| Stand-in separation | `standin = true` in the candidates file | stand-in runs go to `runs/standin/`, reports carry a banner, they can never claim superiority or be promoted, and pooling them with a real candidate's runs is refused |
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

`analyse` is the main tool. For every lost game, and every draw where the candidate's
own evals showed it at least +150, it does the following:

1. The **judge** scores every position. The default is official SF 18 at 50k nodes with
   a fresh hash, which takes about 12 s per game per core on the cloud box, including the turn checks.
2. It finds the **turn**, using the definition from `e1/pgnloss.py`: the first candidate
   move that lost 50 cp or more and was never recovered. It also finds the **decisive**
   ply, the first one from which the candidate stays at -300 or worse. Both get a phase
   label based on material.
3. It checks three things at the turn:
   - the **comparison engine's** move (default: the match opponent at its match budget);
   - the **candidate at 4x its budget**, with the result judged by the judge;
   - a **second judge** (default SF 17.1) re-scoring the position before and after the
     move.
4. It gives the record flags and one primary label, in this priority order: `conversion`,
   `shared` (the comparison engine makes the same move), `search` (more budget finds a
   better move), `missed_tactic`, `defence`, `eval_error` (its own score was at least
   100 cp more optimistic than the judge's), `ranking`.

Beside the primary label, each turn gets four labels:
- `opening`: the turn is within 10 plies of book exit.
- `endgame`: 12 pieces or fewer on the board, or no queens and at most 2 minor or major
  pieces per side.
- `time`: clock games only. Less than 10% of the base clock was left, or the move took
  at least 3x the median think.
- `blunder`: the judge saw a drop of at least 200 cp and the second judge confirmed at
  least 200 cp.

The summary gives every category's share of turning moves with a 95% interval.

Only records marked `verified` (both judges agree the move lost at least 50 cp) should
become training targets. In the first smoke run, 1 of 6 was not verified. Syzygy
tablebases replace the judge in positions they cover when you give `--syzygy DIR`.
The output keeps `e1/pgnloss.py`'s `summary` and `games` keys.

```bash
python3 -m challenger analyse RUN_DIRS --out loss.json [--judge sf_18:nodes=50000] \
    [--verify sf_17.1:nodes=50000|none] [--reference opponent|none|sf_16.1:nodes=16000] \
    [--deeper 4] [--syzygy DIR] [--workers 2]
```

`losses` is the cheap pre-pass. It writes `losses.jsonl` (one record per lost game or missed win: opponent,
opening, colours, a turning-point ply and the FEN before it, both engines' evals there,
and a hint: `eval_disagreement`, `already_worse` or `unclear`) and `losses.pgn`. The
triage uses only the engines' own PGN evals, so it is a pointer, not a verdict.
`e1/pgnloss.py` remains the chess lab's E1-specific tool, which compares against the
original small net. It can still be run through `losses --analyser`.

## Stand-ins and real candidates

Until our own engines exist, runs use stand-ins (an older Stockfish, a toy engine).
Mark them `standin = true`. The first real candidate evaluation then starts from a clean
`runs/real/` tree, and no command will pool it with stand-in results.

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
- Opponent pool scheduling for continuous play (which opponent and openings next).
