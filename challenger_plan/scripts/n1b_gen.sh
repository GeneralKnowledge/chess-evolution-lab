#!/bin/sh
# gen.sh NODES START ROUNDS NAME
cd /tmp/n1b && /tmp/chw/fastchess/fastchess -engine cmd=/tmp/n1b/sf.sh name=A option.EvalFileSmall=/mnt/project-files/chess-nets/D1-g1-Gp.nnue -engine cmd=/tmp/n1b/sf.sh name=B option.EvalFileSmall=/mnt/project-files/chess-nets/D1-g1-Gp.nnue -each tc=inf nodes=$1 option.Threads=1 option.Hash=16 -openings file=/tmp/n1b/openings.epd format=epd order=sequential start=$2 -games 1 -rounds $3 -concurrency 4 -pgnout file=/tmp/n1b/$4.pgn -recover > /tmp/n1b/$4.log 2>&1
