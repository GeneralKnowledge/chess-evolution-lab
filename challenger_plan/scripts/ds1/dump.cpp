// binpack -> TSV: game_id fen score result ply move (non-check, best move not a capture; keep prob P)
#include "lib/binpack.h"
#include <cstdio>
#include <random>
int main(int argc, char** argv) {
    binpack::CompressedTrainingDataEntryReader r(argv[1]);
    double keep = atof(argv[2]); long limit = atol(argv[3]);
    std::mt19937_64 rng(860000); std::uniform_real_distribution<double> u(0, 1);
    long game = 0, out = 0; int lastPly = -1;
    while (r.hasNext() && out < limit) {
        auto e = r.next();
        if ((int)e.ply <= lastPly) ++game;
        lastPly = e.ply;
        if (e.pos.isCheck() || e.isCapturingMove() || u(rng) > keep) continue;
        printf("%ld\t%s\t%d\t%d\t%d\t%s\n", game, e.pos.fen().c_str(), e.score, e.result, e.ply,
               chess::uci::moveToUci(e.pos, e.move).c_str());
        ++out;
    }
    fprintf(stderr, "games %ld out %ld\n", game, out);
}
