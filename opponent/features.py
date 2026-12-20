"""Observer-side analysis of every observed opponent move.

For each position the opponent faced, the observer (our side) computes, on its own CPU:
  * reference analysis: Stockfish 18 MultiPV 8 at 1k / 16k / 128k nodes (fresh hash), and
  * simulations: what each library simulator (its own copy of a candidate engine, fresh
    hash, same node limit) would play there.
Nothing here reads the opponent's process, hash, evaluation or options: only the move
history visible on the board.

Usage: python -m opponent.features --run runs/o1 [--workers 4] [--stateful]
Writes <run>/features.jsonl (one record per observed move; resumable); with --stateful,
<run>/sims_state.jsonl (game-replay simulators, see stateful_sims_game).
"""

from __future__ import annotations

import argparse
import json
import os
from multiprocessing import Pool

import chess
import chess.engine

from .configs import REF_BUDGETS, REF_MULTIPV, SIMULATORS, sf_path

MATE_CP = 2000  # mate scores are clipped to +-MATE_CP (side-to-move view)


def score_cp(s: chess.engine.PovScore) -> int:
    v = s.relative.score(mate_score=100_000)
    return max(-MATE_CP, min(MATE_CP, int(v)))


class Observer:
    def __init__(self) -> None:
        self.eng: dict[str, chess.engine.SimpleEngine] = {}
        for tag in {"sf_18"} | {s.version for s in SIMULATORS}:
            e = chess.engine.SimpleEngine.popen_uci(sf_path(tag))
            e.configure({"Threads": 1, "Hash": 16})
            self.eng[tag] = e

    def analyse(self, board: chess.Board) -> dict:
        ref = {}
        for nodes in REF_BUDGETS:
            info = self.eng["sf_18"].analyse(board, chess.engine.Limit(nodes=nodes),
                                             multipv=REF_MULTIPV, game=object())
            ref[str(nodes)] = {i["pv"][0].uci(): score_cp(i["score"]) for i in info if i.get("pv")}
        sims = {}
        for s in SIMULATORS:
            r = self.eng[s.version].play(board, chess.engine.Limit(nodes=s.nodes), game=object())
            sims[s.name] = r.move.uci()
        return {"ref": ref, "sims": sims}

    def close(self) -> None:
        for e in self.eng.values():
            try:
                e.quit()
            except Exception:  # noqa: BLE001
                pass


def featurise_game(game: dict) -> list[dict]:
    obs = Observer()
    try:
        out = []
        for o in game["observations"]:
            board = chess.Board(game["start_fen"])
            for m in o["history"]:
                board.push_uci(m)
            rec = {"game_id": game["game_id"], "opponent": game["opponent"], "ply": o["ply"],
                   "fen": board.fen(), "move": o["move"], "time_ms": o["time_ms"],
                   "legal": [m.uci() for m in board.legal_moves]}
            if len(rec["legal"]) > 1:
                rec.update(obs.analyse(board))
            out.append(rec)
        return out
    finally:
        obs.close()


def stateful_sims_game(game: dict) -> list[dict]:
    """Replay simulators through the whole game, as the opponent would have searched it.

    Each simulator keeps one process per game (no ucinewgame between moves), sees the
    same start position + move list the opponent saw, and searches only the opponent's
    turns. For a deterministic single-thread node-limited engine this can reproduce its
    moves exactly; with time limits or several threads it cannot. Still observer-side:
    it uses only the public move history.
    """
    engines = {}
    try:
        for s in SIMULATORS:
            e = chess.engine.SimpleEngine.popen_uci(sf_path(s.version))
            e.configure({"Threads": 1, "Hash": 16})
            engines[s.name] = (s, e, object())
        out = []
        for o in game["observations"]:
            board = chess.Board(game["start_fen"])
            for m in o["history"]:
                board.push_uci(m)
            sims = {}
            for name, (s, e, gid) in engines.items():
                sims[name] = e.play(board, chess.engine.Limit(nodes=s.nodes), game=gid).move.uci()
            out.append({"game_id": game["game_id"], "ply": o["ply"], "sims_state": sims})
        return out
    finally:
        for _, e, _ in engines.values():
            try:
                e.quit()
            except Exception:  # noqa: BLE001
                pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--stateful", action="store_true",
                    help="write sims_state.jsonl (game-replay simulators) instead of features.jsonl")
    a = ap.parse_args()
    games = [json.loads(line) for line in open(os.path.join(a.run, "games.jsonl"))]
    path = os.path.join(a.run, "sims_state.jsonl" if a.stateful else "features.jsonl")
    fn = stateful_sims_game if a.stateful else featurise_game
    done = set()
    if os.path.exists(path):
        done = {json.loads(line)["game_id"] for line in open(path)}
    todo = [g for g in games if g["game_id"] not in done]
    with Pool(a.workers) as pool, open(path, "a") as f:
        for i, recs in enumerate(pool.imap_unordered(fn, todo), 1):
            for r in recs:
                f.write(json.dumps(r) + "\n")
            f.flush()
            if i % 10 == 0 or i == len(todo):
                print(f"{i}/{len(todo)} games featurised", flush=True)


if __name__ == "__main__":
    main()
