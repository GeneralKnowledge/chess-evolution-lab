#!/usr/bin/env bash
# Stockfish Challenger Lab setup: pinned official Stockfish binaries, fastchess and the
# opening books, all into $CHALLENGER_HOME (default ~/challenger-work). Nothing
# GPL-licensed is copied into this repository. Re-running is cheap (skips what exists).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
W="${CHALLENGER_HOME:-$HOME/challenger-work}"
mkdir -p "$W"/{stockfish,books}
python3 -c "import chess, tomllib, evolution_core" 2>/dev/null || pip install --quiet chess \
  "evolution-core @ git+https://github.com/GeneralKnowledge/evolution-core@69caa8fe435a5465abfad03430e99dbe36db2c14"

eval "$(python3 - "$HERE/lab.toml" <<'PY'
import sys, tomllib, shlex
c = tomllib.load(open(sys.argv[1], "rb"))
s = c["stockfish"]
print("ASSET=" + shlex.quote(s["asset"]), "MEMBER=" + shlex.quote(s["member"]))
print("VERSIONS=" + shlex.quote(" ".join(f"{v}:{d['sha256']}" for v, d in s["versions"].items())))
print("FC_REPO=" + shlex.quote(c["fastchess"]["repo"]), "FC_COMMIT=" + c["fastchess"]["commit"])
print("BOOKS=" + shlex.quote(" ".join(f"{d['file']}|{d['url']}|{d['sha256']}" for d in c["openings"]["sets"].values())))
PY
)"

for vs in $VERSIONS; do
  v=${vs%%:*}; sha=${vs#*:}; dst="$W/stockfish/$v/stockfish"
  if [ ! -x "$dst" ]; then
    t=$(mktemp -d); mkdir -p "$W/stockfish/$v"
    curl -fsSL -o "$t/sf.tar" "https://github.com/official-stockfish/Stockfish/releases/download/$v/$ASSET"
    tar xf "$t/sf.tar" -C "$t"; cp "$(find "$t" -type f -name "$MEMBER" | head -1)" "$dst"; rm -rf "$t"
  fi
  echo "$sha  $dst" | sha256sum -c --quiet || { echo "$v: sha256 mismatch"; exit 1; }
done

if [ ! -x "$W/fastchess/fastchess" ]; then
  git clone -q "$FC_REPO" "$W/fastchess" && git -C "$W/fastchess" checkout -q "$FC_COMMIT"
  make -C "$W/fastchess" -j"$(nproc)" >/dev/null
fi

for b in $BOOKS; do
  IFS='|' read -r f url sha <<<"$b"
  if [ ! -f "$W/books/$f" ]; then
    curl -fsSL -o "$W/books/$f.zip" "$url" && (cd "$W/books" && unzip -o -q "$f.zip" && rm "$f.zip")
  fi
  echo "$sha  $W/books/$f" | sha256sum -c --quiet || { echo "$f: sha256 mismatch"; exit 1; }
done

cd "$HERE"
python3 -m challenger verify
python3 -m challenger openings
echo "ready in $W"
