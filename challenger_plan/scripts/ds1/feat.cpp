// binpack -> records for DS1: filters (non-check, best move not a capture), keep prob P (rng 860000),
// up to LIMIT positions. Writes OUT.fen (one FEN per line) and OUT.bin (packed records):
// int32 game, int16 score(stm cp, 5000-node search), int8 result(stm), int16 ply, int8 stm, int8 bucket, int8 pieces,
// int16 W[32], int16 B[32] (HalfKAv2_hm, -1 padded; mirrors nnuec/sf18.halfka_indices)
#include "lib/binpack.h"
#include <cstdio>
#include <random>
static const int KB[64] = {28,29,30,31,31,30,29,28,24,25,26,27,27,26,25,24,20,21,22,23,23,22,21,20,16,17,18,19,19,18,17,16,
                           12,13,14,15,15,14,13,12,8,9,10,11,11,10,9,8,4,5,6,7,7,6,5,4,0,1,2,3,3,2,1,0};
#pragma pack(push, 1)
struct Rec { int32_t game; int16_t score; int8_t result; int16_t ply; int8_t stm, bucket, pieces; int16_t W[32], B[32]; };
#pragma pack(pop)
int main(int argc, char** argv) {
    binpack::CompressedTrainingDataEntryReader r(argv[1]);
    double keep = atof(argv[2]); long limit = atol(argv[3]);
    FILE* ff = fopen((std::string(argv[4]) + ".fen").c_str(), "w");
    FILE* fb = fopen((std::string(argv[4]) + ".bin").c_str(), "wb");
    std::mt19937_64 rng(860000); std::uniform_real_distribution<double> u(0, 1);
    long game = 0, out = 0; int lastPly = -1;
    while (r.hasNext() && out < limit) {
        auto e = r.next();
        if ((int)e.ply <= lastPly) ++game;
        lastPly = e.ply;
        if (e.pos.isCheck() || e.isCapturingMove() || u(rng) > keep) continue;
        Rec rec; rec.game = (int32_t)game; rec.score = e.score; rec.result = (int8_t)e.result; rec.ply = e.ply;
        rec.stm = e.pos.sideToMove() == chess::Color::White ? 1 : 0;
        for (int i = 0; i < 32; ++i) rec.W[i] = rec.B[i] = -1;
        int n = 0;
        for (int persp = 0; persp < 2; ++persp) {
            bool white = persp == 0; int flip = white ? 0 : 56;
            int ksq = (int)e.pos.kingSquare(white ? chess::Color::White : chess::Color::Black);
            int orient = (ksq & 7) < 4 ? 7 : 0; int kb = KB[ksq ^ flip] * 704; int k = 0;
            for (int sq = 0; sq < 64; ++sq) {
                auto pc = e.pos.pieceAt(chess::Square(sq));
                if (pc == chess::Piece::none()) continue;
                int pt = (int)chess::ordinal(pc.type()); bool pw = pc.color() == chess::Color::White;
                int base = pt == 5 ? 640 : (2 * pt + (pw == white ? 0 : 1)) * 64;
                (white ? rec.W : rec.B)[k++] = (int16_t)((sq ^ orient ^ flip) + base + kb);
            }
            n = k;
        }
        rec.pieces = (int8_t)n; rec.bucket = (int8_t)((n - 1) / 4);
        fwrite(&rec, sizeof rec, 1, fb);
        fprintf(ff, "%s\n", e.pos.fen().c_str());
        ++out;
    }
    fclose(ff); fclose(fb);
    fprintf(stderr, "games %ld out %ld recsize %zu\n", game, out, sizeof(Rec));
}
