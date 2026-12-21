"""A tiny UCI engine for tests: plays a seeded random legal move, or a one-ply
material greedy move with `--greedy`. Never use it as evidence of anything."""

from __future__ import annotations

import random
import sys

import chess

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def material(b: chess.Board, color: bool) -> int:
    return sum(VAL[p.piece_type] * (1 if p.color == color else -1) for p in b.piece_map().values())


def main():
    greedy = "--greedy" in sys.argv
    rng = random.Random(7)
    board = chess.Board()
    for line in sys.stdin:
        tok = line.split()
        if not tok:
            continue
        if tok[0] == "uci":
            print(f"id name {'Greedy' if greedy else 'Random'}Mover\nid author challenger tests\nuciok", flush=True)
        elif tok[0] == "isready":
            print("readyok", flush=True)
        elif tok[0] == "ucinewgame":
            rng.seed(7)
        elif tok[0] == "position":
            if tok[1] == "startpos":
                board, rest = chess.Board(), tok[2:]
            else:
                i = tok.index("moves") if "moves" in tok else len(tok)
                board, rest = chess.Board(" ".join(tok[2:i])), tok[i:]
            if rest and rest[0] == "moves":
                for m in rest[1:]:
                    board.push_uci(m)
        elif tok[0] == "go":
            moves = list(board.legal_moves)
            if greedy:
                me = board.turn
                def score(m):
                    board.push(m)
                    s = material(board, me) + (100 if board.is_checkmate() else 0)
                    board.pop()
                    return s
                best = max(score(m) for m in moves)
                moves = [m for m in moves if score(m) == best]
            m = rng.choice(moves)
            print(f"info depth 1 score cp 0 nodes 1\nbestmove {m.uci()}", flush=True)
        elif tok[0] == "quit":
            break


if __name__ == "__main__":
    main()
