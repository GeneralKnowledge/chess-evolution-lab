#!/bin/bash
T=/tmp/p4/scripts/train_one.sh
$T S25 /tmp/p4/M/w25.npz 2.479 1 2 & $T S25h /tmp/p4/M/w25.npz 2.479 0.5 2 & wait
$T S25L /tmp/p4/M/w25.npz 4.957 1 2 & $T S50 /tmp/p4/M/w50.npz 1.629 1 2 & wait
$T S50h /tmp/p4/M/w50.npz 1.629 0.5 2 & $T S50L /tmp/p4/M/w50.npz 3.258 1 2 & wait
echo ALLDONE > /tmp/p4/students/ALLDONE
