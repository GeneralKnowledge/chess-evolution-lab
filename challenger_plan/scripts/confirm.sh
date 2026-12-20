#!/bin/bash
export CHALLENGER_HOME=/tmp/chw
for n in S25 S25h S0; do for s in 840001 840002; do
  [ -f /tmp/p4/confirm/$n-$s/result.json ] && continue
  python3 /tmp/p4/scripts/h2h.py --role dev_heldout --seed $s --per-set 84 --cand $n=/tmp/p4/students/$n/net.nnue --ref D1=/mnt/project-files/chess-nets/D1-g1-Gp.nnue --out /tmp/p4/confirm/$n-$s --purpose "P4a confirmation $n vs D1 (challenger_plan/p4a-plan.json)"
done; done
echo DONE > /tmp/p4/confirm/DONE
