# Chess Evolution Lab

A neural-network compression lab that uses chess as its measuring stick. Stockfish's
search stays fixed; only its NNUE evaluation weights are compressed, and every
compressed net plays the original under fixed conditions.

## Install

```bash
pip install -r requirements.txt   # numpy, python-chess, evolution-core, compression-core (torch only for e1b training)
./setup.sh                        # Stockfish 18 + chesslab patch, nets, fastchess, UHO book (outside this repo)
CHESSLAB_SMALL_NET=~/chesslab-work/nets/nn-37f18f62d772.nnue python -m pytest -q tests
```

Licence: GPL-3.0-or-later (the lab includes a Stockfish patch and code derived from Stockfish
sources, and imports python-chess). No Stockfish net, compressed net or binary is ever committed.
Moved here from GeneralKnowledge/1060 (`experiments/chesslab/`) with its history; see
[PROVENANCE.md](PROVENANCE.md).

## E1: How much chess knowledge fits in one megabyte?

| Path | What |
|---|---|
| `nnuec/` | Stockfish-specific part only: `sf18.py` (byte-identical reader/writer for Stockfish 18 `.nnue` files) and `wasm.py` (net recovery from the npm build). The model-independent compression code (quantisation, mixed precision, NQC1 packing, LEB128, QAT) now comes from [compression-core](https://github.com/GeneralKnowledge/compression-core); the lab funnel, NSGA-II and resource monitoring from [evolution-core](https://github.com/GeneralKnowledge/evolution-core). |
| `e1/variants.py` | The E1 variants (K0 original, K1 INT16 null test, K2 INT8, K3 INT4, K4 INT2, Kt ternary, Kb binary, M1 1 MB candidate) and the fake-quantisation builder. |
| `e1/match.py` | One fixed-condition match with fastchess. |
| `e1/positions.py`, `e1/evalerr.py` | Fixed 9,000-position set (3,000 per phase) and static-eval error against the original. |
| `e1/run_e1.py` | Runs everything for one net and appends to `results.jsonl`. |
| `e1/site.py` | Builds the one-page results site. |
| `patches/sf18-chesslab.patch` | Stockfish 18 patch: `CHESSLAB_NET=big|small` forces one net; `rawevals <file>` prints raw net outputs. Default behaviour unchanged (bench 2050811). |
| `setup.sh` | Pinned setup: Stockfish 18 + patch, the two official nets, fastchess, UHO book. |

### Stockfish 18 NNUE in one paragraph

Two nets. The big net (`nn-c288c895ea92`, 108.9 MB file) has a 1024-wide feature
transformer fed by two feature sets: FullThreats (79,856 inputs, int8 weights, 82 M
weights stored raw) and HalfKAv2_hm piece-square features (22,528 inputs, int16, 23 M
weights, LEB128-compressed), plus 8-bucket PSQT terms (int32). The small net
(`nn-37f18f62d772`, 3.5 MB) has only HalfKAv2_hm with width 128 (2.9 M int16 weights).
Both end in 8 layer stacks (chosen by piece count) of 1024|128 -> 16 -> 32 -> 1 int8
layers, which are tiny (0.14 M / 0.025 M weights). Stockfish uses the small net only
when the material balance is lopsided. So almost all bytes are in the feature
transformer, and that is what E1 compresses.

### Measurement rules

* Fake quantisation: quantise, dequantise, round back onto Stockfish's integer grid, so
  the stock runtime plays with exactly what the packed file holds. Sizes are measured on
  the packed container (and its xz-compressed form), never estimated.
* Matches use fixed nodes per move (knowledge, not speed), one thread, colour-reversed
  pairs from UHO_Lichess_4852_v1 in a fixed random order; Elo with 95% error bars
  (pentanomial). Small-net matches force the small net everywhere.
* Speed and memory are reported, but with fake quantisation they cannot change; a
  runtime that decodes packed weights is a separate step.
* Licence: Stockfish and its nets are GPL-3.0. This directory holds only our own code
  and a patch; nets, Stockfish builds and compressed nets stay out of the repository.

### Run

```bash
./setup.sh                                   # ~2 min, into ~/chesslab-work
W=~/chesslab-work
python3 e1/positions.py --epd $W/book/UHO_Lichess_4852_v1.epd --pgn GAMES.pgn --out $W/positions-v1.tsv
python3 e1/run_e1.py --net small --pairs 100 --sf $W/sf18/src/stockfish \
  --fastchess $W/fastchess/fastchess --book $W/book/UHO_Lichess_4852_v1.epd \
  --positions $W/positions-v1.tsv --nets $W/nets --work $W/run1
python3 e1/site.py --work $W/run1 --out site
```
