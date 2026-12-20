#!/usr/bin/env bash
# Engine league setup: builds Ethereal and Lc0 at pinned tags and downloads the pinned
# nets into $LEAGUE_HOME (default ~/league-work). Official Stockfish and fastchess come
# from the Challenger Lab (challenger/setup.sh, $CHALLENGER_HOME). Nothing here is
# committed to the repository. Re-running skips what already exists and re-checks pins.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
W="${LEAGUE_HOME:-$HOME/league-work}"
JOBS="${JOBS:-2}"
mkdir -p "$W"/{engines,nets,src}

eval "$(python3 - "$HERE/league.toml" <<'PY'
import sys, tomllib, shlex
c = tomllib.load(open(sys.argv[1], "rb"))
e = c["engines"]
et, lc = e["ethereal14"], e["lc0-t1"]
print("ET_REPO=" + shlex.quote(et["source"]["repo"]), "ET_TAG=" + et["source"]["tag"], "ET_COMMIT=" + et["source"]["commit"], f"ET_BENCH={et['bench']}")
print("LC_REPO=" + shlex.quote(lc["source"]["repo"]), "LC_TAG=" + lc["source"]["tag"], "LC_COMMIT=" + lc["source"]["commit"])
print("DL=" + shlex.quote(" ".join(f"{d['file']}|{d['url']}|{d['sha256']}" for d in c["downloads"])))
PY
)"

# Ethereal (classical evaluation; its NNUE nets are not public)
ET="$W/engines/ethereal-$ET_TAG/Ethereal"
if [ ! -x "$ET" ]; then
  rm -rf "$W/src/ethereal" && git clone -q --depth 1 -b "$ET_TAG" "$ET_REPO" "$W/src/ethereal"
  [ "$(git -C "$W/src/ethereal" rev-parse HEAD)" = "$ET_COMMIT" ] || { echo "Ethereal $ET_TAG is not $ET_COMMIT"; exit 1; }
  make -C "$W/src/ethereal/src" -j"$JOBS" basic >/dev/null 2>&1
  mkdir -p "$(dirname "$ET")" && cp "$W/src/ethereal/src/Ethereal" "$ET"
fi
B=$(cd /tmp && "$ET" bench 2>&1 | awk '/OVERALL/{print $2}')
[ "$B" = "$ET_BENCH" ] || { echo "Ethereal bench $B != $ET_BENCH"; exit 1; }
echo "ethereal14: ok (bench $B)"

# Lc0, CPU BLAS backend. Meson's has_header check ignores the Eigen include path, so the
# check is given the dependency (otherwise meson tries to download Eigen from wrapdb).
LC="$W/engines/lc0-$LC_TAG/lc0"
if [ ! -x "$LC" ]; then
  python3 -c "import mesonbuild" 2>/dev/null || pip install --quiet meson
  for p in libopenblas-dev libeigen3-dev pkg-config ninja-build; do dpkg -s "$p" >/dev/null 2>&1 || NEED="${NEED:-} $p"; done
  [ -z "${NEED:-}" ] || { echo "install first: sudo apt-get install$NEED"; exit 1; }
  rm -rf "$W/src/lc0" && git clone -q --depth 1 -b "$LC_TAG" --recurse-submodules "$LC_REPO" "$W/src/lc0"
  [ "$(git -C "$W/src/lc0" rev-parse HEAD)" = "$LC_COMMIT" ] || { echo "Lc0 $LC_TAG is not $LC_COMMIT"; exit 1; }
  sed -i "s|cc.has_header('Eigen/Core')|cc.has_header('Eigen/Core', dependencies: eigen_dep)|" "$W/src/lc0/meson.build"
  OB=$(dirname "$(find /usr/lib -name 'libopenblas.so*' | head -1)")
  (cd "$W/src/lc0" && meson setup build --buildtype release -Dplain_cuda=false -Dcudnn=false -Dgtest=false \
      -Dopencl=false -Ddx=false -Dopenblas_libdirs="$OB" >/dev/null && ninja -C build -j"$JOBS" >/dev/null)
  mkdir -p "$(dirname "$LC")" && cp "$W/src/lc0/build/lc0" "$LC"
fi
echo "lc0: ok ($LC_TAG)"

for d in $DL; do
  IFS='|' read -r f url sha <<<"$d"
  [ -f "$W/$f" ] || curl -fsSL -o "$W/$f" "$url"
  echo "$sha  $W/$f" | sha256sum -c --quiet || { echo "$f: sha256 mismatch"; exit 1; }
done
echo "nets: ok"

# Our engines (K0, D1) need the chess lab's patched Stockfish (repo-root setup.sh) and the
# variables of challenger/candidates.challenger.toml.
for v in CHESSLAB_SF CHESSLAB_NETS CHALLENGER_D1; do
  [ -n "${!v:-}" ] || echo "note: set $v to play our engines (see challenger/candidates.challenger.toml)"
done
echo "ready in $W"
