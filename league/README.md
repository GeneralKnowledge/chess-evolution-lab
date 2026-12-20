# Engine league

A standing league of differently designed chess engines that our engines play, so that
(1) stronger and different opponents expose weaknesses our own tests miss, and (2) their
games become examples of how other search strategies, evaluations and playing styles
solve positions. It is a workstream beside the Challenger Lab, not part of its first
evolved-challenger milestone, and it uses the Challenger Lab's harness (match runner,
records, openings, statistics, loss analyser) instead of a copy.

| Stage | Work | State |
|---|---|---|
| E0 | Engine league, reproducible match records | built (this directory) |
| E1 | Automatic loss and missed-win diagnosis | built (`diagnose`) |
| E2 | Engine fingerprinting and move prediction | other thread; reads `index.jsonl` |
| E3 | Chess Ideas Library, verified training positions | next |
| E4 | Evolved nets and search improvements | later |
| E5 | Fresh-seed competition | later |

## The rule: equal nodes AND equal time

Every pairing is played under both conditions, so a faster engine is never mistaken for
a smarter one, or the reverse.

- **equal_nodes:** both engines search the same number of positions per move, each counted
  in its own unit: alpha-beta nodes (Stockfish, Ethereal, ours) or tree visits (Lc0,
  Maia). Both reuse earlier work as they normally do (Stockfish keeps its hash, Lc0
  counts visits carried over in its tree). One Lc0 visit costs far more than one
  alpha-beta node, so a pairing whose units differ is marked `node units differ` and
  never pooled with same-unit results.
- **equal_time:** both engines get the same clock (base + increment, one thread each),
  scaled by this machine's single-thread speed against a reference of 1.0 M nps
  (Stockfish 18 `bench`). It is a real clock, so time allocation is part of the test.
- **native** (extra): an engine's defining configuration. Maia plays at 1 node (pure
  policy), which is what makes it human-like.

`standings` puts the two side by side and reports the **speed gap** (equal_time Elo minus
equal_nodes Elo, with a 95% interval). A level an engine cannot afford on the machine
(`max_nodes`, `max_tc_s` in `league.toml`) is listed as "not run (cost)", never dropped.

## Roster (`league.toml`)

| id | family | what it is for |
|---|---|---|
| sf18, sf17.1, sf16, sf18-h256 | stockfish | tactical and calculation benchmark; versions, nets and a hash variant (official pinned binaries from the Challenger Lab) |
| ethereal14 | ethereal | an independent alpha-beta engine with a hand-crafted evaluation (built from tag v14.00; its NNUE nets are not public, so this is the classical engine) |
| lc0-t1 | lc0 | the neural approach: PUCT search with the T1-256x10 distilled net |
| maia1100, maia1500, maia1900 | maia | human-like play (Lc0 with Maia nets): practical, predictable mistakes |
| k0-small, d1-small | ours | our history: K0 (original small net) and D1 (the frozen champion); future challengers are added here |

Our engines are defined once, in `challenger/candidates.challenger.toml`, and named here
with `candidate = ...`.

Hardware caveat: on cloud CPU, Lc0 with the T1 net runs at about 60 visits per second on
one thread. Its CPU results understate it badly; its real strength needs a GPU (the 1060
laptop), which needs the user's go.

## Setup (Linux, CPU)

```bash
challenger/setup.sh            # official Stockfish binaries, fastchess, books, opening pools
setup.sh                       # repo root: the chess lab's patched SF18 + nets (for K0/D1)
league/setup.sh                # Ethereal v14.00, Lc0 v0.32.1 (BLAS), Leela T1 + Maia nets
export CHESSLAB_SF=~/chesslab-work/sf18/src/stockfish CHESSLAB_NETS=~/chesslab-work/nets \
       CHALLENGER_D1=/path/to/D1-g1-Gp.nnue
cd league && PYTHONPATH=../challenger python3 -m pytest -q tests
```

Lc0 needs `libopenblas-dev libeigen3-dev pkg-config ninja-build` and meson. Every source is
pinned by tag and commit, every engine we build by its `bench` signature, every net by
sha256. Nothing GPL-licensed is committed. The T1 net comes from a Hugging Face mirror
(`notune/lc0-nets-backup`) because storage.lczero.org is not reachable from the cloud box;
its sha256 is pinned.

## Commands (from `league/`, with `PYTHONPATH=../challenger`)

```bash
python3 -m league roster
python3 -m league play --ours d1-small,k0-small --vs sf18,ethereal14,maia1900 \
    --conditions equal_nodes,equal_time,native --nodes 256,2048 --tc 5+0.05 \
    --sets uho,noob3 --seeds 830001 --pairs 6
python3 -m league standings
python3 -m league diagnose --ours d1-small --out diag/d1.json --workers 4
```

Openings are the Challenger Lab's search-role pools (three books, salted role split);
the league never touches dev_heldout or final openings. League seeds are 830001-830003
(declared in `challenger/lab.toml`).

## Records

`$LEAGUE_HOME/runs/<condition>/<level>/<a>__vs__<b>/<set>-<seed>/` holds the Challenger
Lab's match records: `manifest.json` (engine commands, options, sha256 of binaries and
nets, limits, openings, fastchess command and commit, machine, code revision, and a
`league` block with condition, families and machine nps), `games.pgn` (score, depth, time
and nodes for every move), `pairs.jsonl`, `result.json`.

`$LEAGUE_HOME/index.jsonl` has one line per finished match: engine ids, families, our/their
side, condition, level, set, seed, run directory and result. This is the input for
fingerprinting and move prediction (E2): every game is labelled with the engine family
and exact configuration that played it.

## E1: the diagnostic report

`diagnose` runs the Challenger Lab's analyser on every lost game and every draw from a
winning position (judge Stockfish 18 at 50k nodes, second judge Stockfish 17.1, turning
move, decisive move, verification), then probes the turning move on two axes.

**What went wrong** (several can hold):
- *tactical:* the judge's refutation of our move, or the judge's own move, wins at least
  2 pawns of material within 6 plies (pending exchanges finished), or it allows mate.
  Motifs are named where found: fork, pin, hanging piece, discovered attack, mating attack.
- *positional:* no tactic. The report lists what our move changed compared with the
  judge's: an exchange, doubled or isolated pawns, passed pawns, holes in our camp, king
  shelter, the bishop pair.
- *endgame:* the turn position is an endgame. The report notes conversion, defence,
  king activity (king further from the centre than after the judge's move) and whether it
  is in tablebase range (7 pieces or fewer; exact with `--syzygy DIR`).

**Why it went wrong.** This axis separates a bad evaluation from a bad search decision:
- *search:* our engine knows better but didn't find it. When it is shown both moves (UCI
  `searchmoves`), it scores the judge's move higher, either at its own budget
  (`selection`) or at 4x (`budget`). Or a 4x search plays a better move. Or its choice
  changes back and forth across budgets of 0.25x to 4x (`unstable`). `horizon` is noted
  beside: it was at least 100 cp too optimistic, and its own eval met the judge's within
  two moves. `history` means a fresh search does not repeat the move it played. The
  mistake came from game state such as the hash contents.
- *evaluation:* our engine doesn't know better. Even when it is shown the judge's move,
  at its own budget and at 4x, it still prefers its own move, and 4x doesn't change its
  choice. The net misjudges the resulting positions.
- *time* (clock games only): `hurried` means less than 0.5x its median think while more
  budget changes the move. `overspent` means 3x the median or more. `low_clock` means
  under 10% of the base clock left.
- *opponent_modelling:* the opponent's actual reply was not the reply our principal
  variation expected, and our own eval then dropped 100 cp or more.

The output is a JSON file with every game and a summary, plus a Markdown report with
shares and 95% intervals. Each verdict is evidence from the judge and our own engine at
the stated budgets, not proof. Only `verified` turns, where both judges agree, should
move on to E3.

## E3 (next): Chess Ideas Library

For each verified, interesting position the library will keep: our move and eval, the
opponent's move and analysis, which engine family found it, the E1 diagnosis (evaluation
or search), a proposed change (training position or search idea) and the result of an
independent test. An opponent's move is never a label by itself. It becomes one only
after deeper independent analysis (a stronger judge budget and a second engine, plus
tablebases where they apply) agrees.
