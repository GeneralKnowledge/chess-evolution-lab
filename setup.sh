#!/usr/bin/env bash
# Chess Evolution Lab E1 setup: Stockfish 18 + chesslab patch, the two official nets,
# fastchess and the UHO opening book, all pinned. Everything goes to $CHESSLAB_HOME
# (default ~/chesslab-work); nothing GPL-licensed is copied into this repository.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
W="${CHESSLAB_HOME:-$HOME/chesslab-work}"
ARCH="${SF_ARCH:-native}"
# Build jobs: deliberately not every core (laptop thermals). Override with JOBS=N.
JOBS="${JOBS:-2}"
# UHO book pinned to an official-stockfish/books commit and checked by SHA-256.
BOOKS_COMMIT=37751b08db745aa02babfa74056dd1168b9da803
BOOK_ZIP_SHA256=4e298f11e8acfa106babe02968f2e61582145e7874c59284690b20b9650e0e07
BOOK_EPD_SHA256=7a7f6470615a69c6cf23d565417701d38732876f480af90d67b42abade35644a
mkdir -p "$W" && cd "$W"
python3 -c "import numpy, chess, evolution_core, compression_core" 2>/dev/null || pip install --quiet -r "$HERE/requirements.txt"

if [ ! -d sf18 ]; then
  git clone -q --depth 1 --branch sf_18 https://github.com/official-stockfish/Stockfish.git sf18
  git -C sf18 apply "$HERE/patches/sf18-chesslab.patch"
fi
if [ ! -f nets/nn-c288c895ea92.nnue ]; then
  mkdir -p npm && (cd npm && npm pack --silent stockfish@18.0.8 >/dev/null && tar xzf stockfish-18.0.8.tgz package/bin/stockfish-18-single.wasm)
  python3 "$HERE/e1/get_nets.py" npm/package/bin/stockfish-18-single.wasm nets
  rm -rf npm
fi
cp nets/*.nnue sf18/src/
[ -x sf18/src/stockfish ] || make -C sf18/src -j"$JOBS" build ARCH="$ARCH" COMP=gcc >/dev/null
BENCH=$(CHESSLAB_NET= sf18/src/stockfish bench 2>&1 | awk '/Nodes searched/{print $4}')
[ "$BENCH" = 2050811 ] || { echo "bench $BENCH != 2050811 (release signature)"; exit 1; }
if [ ! -x fastchess/fastchess ]; then
  git clone -q https://github.com/Disservin/fastchess.git && git -C fastchess checkout -q 319f46bc3e311ea4d6aba1a9fe02d3d1fa932211
  make -C fastchess -j"$JOBS" >/dev/null
fi
if [ ! -f book/UHO_Lichess_4852_v1.epd ]; then
  mkdir -p book && curl -sSL -o book/uho.zip "https://github.com/official-stockfish/books/raw/$BOOKS_COMMIT/UHO_Lichess_4852_v1.epd.zip"
  echo "$BOOK_ZIP_SHA256  book/uho.zip" | sha256sum -c --quiet || { echo "UHO book zip checksum mismatch"; rm -f book/uho.zip; exit 1; }
  (cd book && unzip -o -q uho.zip && rm uho.zip)
fi
echo "$BOOK_EPD_SHA256  book/UHO_Lichess_4852_v1.epd" | sha256sum -c --quiet || { echo "UHO book checksum mismatch"; exit 1; }
echo "ready in $W (bench $BENCH)"
