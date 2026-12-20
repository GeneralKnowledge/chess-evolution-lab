"""Stage 1, fingerprint collection: hidden opponents play the sparring partner.

Each game: a random UHO opening (seeded), the opponent alternates colours, Threads=1.
For every move the opponent makes we record the position before the move (with the full
move history as UCI), the move, and its wall-clock time. Games are capped at --max-plies
(adjudicated as unfinished; their moves still count as observations).

Usage:
  python -m opponent.collect --out runs/o1 --games 24 [--opponents a,b] [--seed 830001]
"""

from __future__ import annotations

import argparse
import json
import os
import random
from multiprocessing import Pool

import chess

from .configs import HELD_OUT, LIBRARY, SPARRING, by_name
from .players import Player


def book_path() -> str:
    home = os.environ.get("CHALLENGER_HOME", os.path.expanduser("~/challenger-work"))
    return os.path.join(home, "books", "UHO_Lichess_4852_v1.epd")


def sample_openings(n: int, seed: int, path: str | None = None) -> list[str]:
    """n distinct EPD lines picked by seeded random byte offsets (no full read)."""
    path = path or book_path()
    size = os.path.getsize(path)
    rng = random.Random(seed)
    out: list[str] = []
    seen: set[str] = set()
    with open(path, "rb") as f:
        while len(out) < n:
            f.seek(rng.randrange(size))
            f.readline()
            line = f.readline().decode().strip()
            if not line or line in seen:
                continue
            seen.add(line)
            out.append(line)
    return out


def epd_to_board(epd: str) -> chess.Board:
    parts = epd.split(";")[0].split()
    return chess.Board(" ".join(parts[:6]) if len(parts) >= 6 else " ".join(parts[:4]) + " 0 1")


def play_game(job: dict) -> dict:
    opp = by_name(job["opponent"])
    me, spar = Player(opp), Player(SPARRING)
    try:
        board = epd_to_board(job["opening"])
        start_fen = board.fen()
        opp_color = chess.WHITE if job["opp_white"] else chess.BLACK
        me.new_game()
        spar.new_game()
        obs = []
        moves: list[str] = []
        while not board.is_game_over(claim_draw=True) and len(moves) < job["max_plies"]:
            if board.turn == opp_color:
                mv, ms = me.play(board)
                obs.append({"ply": len(moves), "history": list(moves), "move": mv.uci(),
                            "time_ms": round(ms, 2), "legal": board.legal_moves.count()})
            else:
                mv, _ = spar.play(board)
            board.push(mv)
            moves.append(mv.uci())
        result = board.result(claim_draw=True) if board.is_game_over(claim_draw=True) else "*"
        return {"game_id": job["game_id"], "opponent": opp.name, "start_fen": start_fen,
                "opp_white": job["opp_white"], "moves": moves, "result": result,
                "observations": obs}
    finally:
        me.close()
        spar.close()


def jobs_for(names: list[str], games: int, seed: int, max_plies: int) -> list[dict]:
    openings = sample_openings(games * len(names), seed)
    jobs = []
    k = 0
    for name in names:
        for g in range(games):
            jobs.append({"game_id": f"{name}-g{g:03d}", "opponent": name, "opening": openings[k],
                         "opp_white": g % 2 == 0, "max_plies": max_plies})
            k += 1
    return jobs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--games", type=int, default=24)
    ap.add_argument("--opponents", default=",".join(o.name for o in LIBRARY + HELD_OUT))
    ap.add_argument("--seed", type=int, default=830001)
    ap.add_argument("--max-plies", type=int, default=160)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    names = [n for n in a.opponents.split(",") if n]
    jobs = jobs_for(names, a.games, a.seed, a.max_plies)
    path = os.path.join(a.out, "games.jsonl")
    done = set()
    if os.path.exists(path):
        done = {json.loads(line)["game_id"] for line in open(path)}
    todo = [j for j in jobs if j["game_id"] not in done]
    with Pool(a.workers) as pool, open(path, "a") as f:
        for i, g in enumerate(pool.imap_unordered(play_game, todo), 1):
            f.write(json.dumps(g) + "\n")
            f.flush()
            if i % 20 == 0 or i == len(todo):
                print(f"{i}/{len(todo)} games", flush=True)
    json.dump({"seed": a.seed, "games": a.games, "opponents": [by_name(n).describe() for n in names],
               "sparring": SPARRING.describe(), "max_plies": a.max_plies},
              open(os.path.join(a.out, "collect_manifest.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
