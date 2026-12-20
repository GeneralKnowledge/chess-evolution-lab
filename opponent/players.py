"""Engines that play moves for an Opponent configuration."""

from __future__ import annotations

import os
import sys
import time

import chess
import chess.engine

from .configs import Opponent, sf_path


class Player:
    """Plays moves for one opponent; keeps its hash across the moves of a game."""

    def __init__(self, opp: Opponent):
        self.opp = opp
        self._game = None
        if opp.kind == "stockfish":
            self.eng = chess.engine.SimpleEngine.popen_uci(sf_path(opp.version))
            self.eng.configure(opp.options)
        elif opp.kind == "chessbot":
            self._init_chessbot()
        else:
            raise ValueError(opp.kind)

    def _init_chessbot(self) -> None:
        home = os.environ.get("CHESSBOT_HOME")
        if not home:
            raise RuntimeError("CHESSBOT_HOME must point at a GeneralKnowledge/ChessBot checkout")
        os.environ["STOCKFISH_PATH"] = sf_path(self.opp.version)
        if home not in sys.path:
            sys.path.insert(0, home)
        from app.engine import StockfishEngine  # type: ignore
        from app.models import MoveRequest  # type: ignore
        from app.policies import choose_move  # type: ignore

        self._cb_engine = StockfishEngine()
        self._cb_engine.start()
        self._cb_req = MoveRequest
        self._cb_choose = choose_move

    def new_game(self) -> None:
        self._game = object()

    def play(self, board: chess.Board) -> tuple[chess.Move, float]:
        t = time.perf_counter()
        if self.opp.kind == "stockfish":
            r = self.eng.play(board, chess.engine.Limit(nodes=self.opp.nodes), game=self._game)
            mv = r.move
        else:
            req = self._cb_req(fen=board.fen(), **self.opp.chessbot)
            mv = self._cb_choose(self._cb_engine, board.copy(), req).move
        return mv, (time.perf_counter() - t) * 1000.0

    def close(self) -> None:
        try:
            if self.opp.kind == "stockfish":
                self.eng.quit()
            else:
                self._cb_engine.close()
        except Exception:  # noqa: BLE001
            pass
