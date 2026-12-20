#!/bin/bash
export CHALLENGER_HOME=/tmp/chw
for n in S0 S0L S25 S25h S25L S50 S50h S50L; do
  [ -f /tmp/p4/screen/$n/result.json ] && continue
  python3 /tmp/p4/scripts/h2h.py --role search --seed 830001 --per-set 100 --cand $n=/tmp/p4/students/$n/net.nnue --ref D1=/mnt/project-files/chess-nets/D1-g1-Gp.nnue --out /tmp/p4/screen/$n
done
echo DONE > /tmp/p4/screen/DONE
