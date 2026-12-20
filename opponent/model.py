"""Stage 2-3: per-opponent move models, Bayesian identification and move prediction.

The move model for one opponent is a conditional logit over the legal moves of a
position: P(m | pos, opp) = softmax_m(w_opp . f(pos, m)). The features f are computed
from public information only (the board and the observer's own analysis, features.py):

  * per reference budget (1k / 16k / 128k nodes): centipawn loss of m against the best
    listed move, "m is the best", "m is not in the top 8";
  * per simulator: "m is what this simulator plays here";
  * style: capture, check, pawn move, promotion, castling, retreat, king move, piece left
    en prise (hanging after the move).

Fitting the same model on all opponents pooled gives the position-only baseline: it uses
the same analysis but no notion of who is playing. Identification is Bayes over the
library: log P(opp | moves) = sum_t log P(m_t | pos_t, opp) / tau, with tau calibrated
on held-back games so reported probabilities are honest.
"""

from __future__ import annotations

import math

import chess
import numpy as np
from scipy.optimize import minimize

from .configs import REF_BUDGETS, SIMULATORS

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
SIM_NAMES = [s.name for s in SIMULATORS]
STYLE = ["capture", "check", "pawn", "promotion", "castle", "retreat", "king", "hanging"]
SIM_PREFIX = {"sims": "sim", "sims_state": "simstate"}


def feature_names(sim_keys: tuple[str, ...] = ("sims",)) -> list[str]:
    """sim_keys: "sims" = fresh-hash simulators, "sims_state" = game-replay simulators."""
    return ([f"loss_{b}" for b in REF_BUDGETS] + [f"top_{b}" for b in REF_BUDGETS]
            + [f"unlisted_{b}" for b in REF_BUDGETS]
            + [f"{SIM_PREFIX[k]}_{n}" for k in sim_keys for n in SIM_NAMES] + STYLE)


FEATURES = feature_names()


def _style(board: chess.Board, m: chess.Move) -> list[float]:
    piece = board.piece_at(m.from_square)
    pt = piece.piece_type if piece else chess.PAWN
    us = board.turn
    fwd = chess.square_rank(m.to_square) - chess.square_rank(m.from_square)
    retreat = float(pt not in (chess.PAWN, chess.KING) and (fwd < 0 if us == chess.WHITE else fwd > 0))
    cap = board.is_capture(m)
    check = board.gives_check(m)
    b2 = board.copy(stack=False)
    b2.push(m)
    hanging = 0.0
    if pt != chess.KING and b2.is_attacked_by(not us, m.to_square) and not b2.is_attacked_by(us, m.to_square):
        captured = board.piece_at(m.to_square)
        if VALUES[pt] - (VALUES[captured.piece_type] if captured else 0) >= 2:
            hanging = 1.0
    return [float(cap), float(check), float(pt == chess.PAWN), float(m.promotion is not None),
            float(board.is_castling(m)), retreat, float(pt == chess.KING), hanging]


def featurise(rec: dict, sim_keys: tuple[str, ...] = ("sims",)) -> tuple[np.ndarray, int, list[str]] | None:
    """(X [n_legal x d], index of played move, legal moves) or None if not informative."""
    legal = rec["legal"]
    if len(legal) < 2 or "ref" not in rec:
        return None
    board = chess.Board(rec["fen"])
    cols = []
    for b in REF_BUDGETS:
        sc = rec["ref"][str(b)]
        best = max(sc.values())
        worst = min(sc.values())
        full = len(sc) >= len(legal)
        loss, top, unl = [], [], []
        for m in legal:
            if m in sc:
                loss.append(min(best - sc[m], 1000) / 100.0)
                top.append(float(sc[m] == best))
                unl.append(0.0)
            else:
                loss.append(min(best - worst + (0 if full else 50), 1000) / 100.0)
                top.append(0.0)
                unl.append(1.0)
        cols.append((loss, top, unl))
    X = []
    for i, m in enumerate(legal):
        mv = chess.Move.from_uci(m)
        row = [c[0][i] for c in cols] + [c[1][i] for c in cols] + [c[2][i] for c in cols]
        for k in sim_keys:
            row += [float(rec[k].get(n) == m) for n in SIM_NAMES]
        row += _style(board, mv)
        X.append(row)
    return np.asarray(X, dtype=np.float64), legal.index(rec["move"]), legal


class MoveModel:
    """Conditional logit with L2 penalty, fitted by L-BFGS."""

    def __init__(self, l2: float = 1.0, dim: int = len(FEATURES)):
        self.l2 = l2
        self.w = np.zeros(dim)

    def fit(self, data: list[tuple[np.ndarray, int]]) -> "MoveModel":
        def nll(w: np.ndarray):
            f, g = 0.0, self.l2 * w.copy()
            f += 0.5 * self.l2 * w @ w
            for X, y in data:
                z = X @ w
                z -= z.max()
                p = np.exp(z)
                p /= p.sum()
                f -= math.log(max(p[y], 1e-300))
                g -= X[y] - p @ X
            return f, g

        r = minimize(nll, self.w, jac=True, method="L-BFGS-B", options={"maxiter": 500})
        self.w = r.x
        return self

    def proba(self, X: np.ndarray) -> np.ndarray:
        z = X @ self.w
        z -= z.max()
        p = np.exp(z)
        return p / p.sum()

    def logp(self, X: np.ndarray, y: int) -> float:
        return math.log(max(self.proba(X)[y], 1e-12))


def posterior(loglik: np.ndarray, tau: float = 1.0) -> np.ndarray:
    """loglik: [n_opp] summed log-likelihoods -> normalised posterior (uniform prior)."""
    z = loglik / tau
    z = z - z.max()
    p = np.exp(z)
    return p / p.sum()


def time_loglik(times_ms: list[float], mu: float, sd: float) -> float:
    """Gaussian on log time per move (side signal; trivially informative under node limits)."""
    x = np.log(np.maximum(np.asarray(times_ms), 0.05))
    return float(np.sum(-0.5 * ((x - mu) / sd) ** 2 - math.log(sd)))
