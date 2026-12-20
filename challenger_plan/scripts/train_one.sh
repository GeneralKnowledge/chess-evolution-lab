#!/bin/bash
# train_one.sh NAME DATA EPOCHS LR_SCALE THREADS
set -e
N=$1; DATA=$2; EP=$3; LS=$4; TH=$5
cd /tmp/rv/cel3
LRF=$(python3 -c "print(0.05*$LS)"); LRD=$(python3 -c "print(0.02*$LS)"); LRP=$(python3 -c "print(1.0*$LS)")
python3 e1b/train.py --data $DATA --net /mnt/project-files/chess-nets/D1-g1-Gp.nnue --scheme none \
  --epochs $EP --lr-ft $LRF --lr-dense $LRD --lr-psqt $LRP --threads $TH --order-seed 0 --out /tmp/p4/students/$N > /tmp/p4/students/$N.log 2>&1
