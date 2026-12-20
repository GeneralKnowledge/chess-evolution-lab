"""Turn engine-league match records (league/ on the league branch) into O1 games.

Each league game gives two observed sides. Only the board, the move list and the time
per move are kept; the engines' own eval / depth / node comments are dropped, because a
real observer does not get them.

Usage:
  python -m opponent.league_import --runs DIR/runs --index DIR/index.jsonl --out runs/o1-league \
      [--condition equal_time] [--max-games 24] [--seed 840001]
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
from collections import defaultdict

import chess
import chess.pgn

TIME_RE = re.compile(r"([0-9.]+)s")


def side_records(pgn_path: str, run: str) -> list[dict]:
    out = []
    with open(pgn_path) as f:
        n = 0
        while (g := chess.pgn.read_game(f)) is not None:
            n += 1
            start = g.headers.get("FEN", chess.STARTING_FEN)
            board = chess.Board(start)
            moves, times = [], []
            for node in g.mainline():
                m = TIME_RE.search(" ".join(node.comments) if hasattr(node, "comments") else (node.comment or ""))
                times.append(float(m.group(1)) * 1000 if m else None)
                moves.append(node.move.uci())
            for colour, tag in ((chess.WHITE, "White"), (chess.BLACK, "Black")):
                engine = g.headers[tag].split("@")[0]
                obs = []
                b = chess.Board(start)
                for ply, mv in enumerate(moves):
                    if b.turn == colour:
                        obs.append({"ply": ply, "history": moves[:ply], "move": mv,
                                    "time_ms": times[ply] if times[ply] is not None else 0.0,
                                    "legal": b.legal_moves.count()})
                    b.push_uci(mv)
                out.append({"source": f"{run}#{n}", "opponent": engine, "start_fen": start,
                            "opp_white": colour == chess.WHITE, "moves": moves,
                            "result": g.headers.get("Result", "*"), "observations": obs})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True, help="directory that holds the league's runs/ tree")
    ap.add_argument("--index", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--condition", default="equal_time")
    ap.add_argument("--max-games", type=int, default=24, help="per engine (sampled, seeded)")
    ap.add_argument("--seed", type=int, default=840001)
    a = ap.parse_args()
    by_engine: dict[str, list[dict]] = defaultdict(list)
    for line in open(a.index):
        r = json.loads(line)
        if r["condition"] != a.condition:
            continue
        pgn = os.path.join(os.path.dirname(a.runs.rstrip("/")), r["run"], "games.pgn")
        for s in side_records(pgn, r["run"]):
            s["condition"] = r["condition"]
            s["tag"] = r["tag"]
            mine = r["a_info"] if s["opponent"] == r["a"] else r["b_info"]
            s["vs"] = r["b"] if s["opponent"] == r["a"] else r["a"]
            s["family"] = mine.get("family")
            s["search"] = mine.get("unit_class")
            by_engine[s["opponent"]].append(s)
    rng = random.Random(a.seed)
    os.makedirs(a.out, exist_ok=True)
    counts = {}
    with open(os.path.join(a.out, "games.jsonl"), "w") as f:
        for eng in sorted(by_engine):
            sides = sorted(by_engine[eng], key=lambda s: s["source"])
            rng.shuffle(sides)
            sides = sides[:a.max_games]
            counts[eng] = len(sides)
            for i, s in enumerate(sides):
                s["game_id"] = f"{eng}-g{i:03d}"
                f.write(json.dumps(s) + "\n")
    json.dump({"source": a.index, "condition": a.condition, "max_games": a.max_games, "seed": a.seed,
               "games_per_engine": counts}, open(os.path.join(a.out, "collect_manifest.json"), "w"), indent=1)
    print(counts)


if __name__ == "__main__":
    main()
