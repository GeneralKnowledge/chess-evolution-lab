"""Opponent library for the Chess Opponent Intelligence workstream (O1).

Every opponent is a named, fully specified configuration (engine binary, UCI options,
search limit). The identifier only ever sees the moves these opponents play (and, as a
separately reported side signal, their time per move); it never sees their internal
search, evaluation or options.

Binaries are the pinned official Stockfish releases that the Challenger Lab's setup.sh
downloads into $CHALLENGER_HOME/stockfish/<tag>/stockfish (sha256 checked there).
ChessBot's Grit personality (GeneralKnowledge/ChessBot) is loaded from $CHESSBOT_HOME
when it is set; it runs on the same Stockfish 18 binary.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def sf_path(tag: str) -> str:
    home = os.environ.get("CHALLENGER_HOME", os.path.expanduser("~/challenger-work"))
    return os.path.join(home, "stockfish", tag, "stockfish")


@dataclass(frozen=True)
class Opponent:
    name: str
    kind: str  # "stockfish" | "chessbot"
    version: str = "sf_18"  # Stockfish release tag
    nodes: int | None = None
    options: dict = field(default_factory=dict)
    chessbot: dict = field(default_factory=dict)  # MoveRequest fields for kind == "chessbot"
    family: str = "stockfish"  # coarse label used for family-level identification
    style: str = "standard"  # standard | weakened | custom
    note: str = ""

    def describe(self) -> dict:
        return {
            "name": self.name, "kind": self.kind, "version": self.version, "nodes": self.nodes,
            "options": self.options, "chessbot": self.chessbot, "family": self.family,
            "style": self.style, "note": self.note,
        }


BASE = {"Threads": 1, "Hash": 16}

# The library: opponents the identifier is allowed to learn fingerprints for.
LIBRARY: list[Opponent] = [
    Opponent("sf18-n2k", "stockfish", "sf_18", 2_000, BASE, note="Stockfish 18, 2k nodes/move"),
    Opponent("sf18-n16k", "stockfish", "sf_18", 16_000, BASE, note="Stockfish 18, 16k nodes/move"),
    Opponent("sf18-n128k", "stockfish", "sf_18", 128_000, BASE, note="Stockfish 18, 128k nodes/move"),
    Opponent("sf17.1-n16k", "stockfish", "sf_17.1", 16_000, BASE, note="Stockfish 17.1, 16k nodes"),
    Opponent("sf16-n16k", "stockfish", "sf_16", 16_000, BASE, note="Stockfish 16, 16k nodes"),
    Opponent("sf18-skill5", "stockfish", "sf_18", 16_000, {**BASE, "Skill Level": 5},
             style="weakened", note="Stockfish 18, Skill Level 5 (randomised weakening), 16k nodes"),
    Opponent("sf18-skill12", "stockfish", "sf_18", 16_000, {**BASE, "Skill Level": 12},
             style="weakened", note="Stockfish 18, Skill Level 12, 16k nodes"),
    Opponent("chessbot-grit", "chessbot", "sf_18", None, {}, {"difficulty": "grit", "fast": True},
             family="custom", style="custom",
             note="ChessBot Grit personality (pawn-heavy trickster, baits greed) on Stockfish 18, fast"),
]

# Held out: never trained on. Used to test that an opponent outside the library is
# reported as uncertain / nearest neighbour rather than confidently mislabelled.
HELD_OUT: list[Opponent] = [
    Opponent("sf18-n48k", "stockfish", "sf_18", 48_000, BASE,
             note="held out: Stockfish 18, 48k nodes (between two library rungs)"),
]

# The sparring partner every hidden opponent plays against. Skill Level gives varied,
# non-repeating games; it is the observer's side of the board, not a test subject.
SPARRING = Opponent("sparring", "stockfish", "sf_18", 8_000, {**BASE, "Skill Level": 14},
                    note="sparring partner: Stockfish 18, Skill Level 14, 8k nodes")

# Simulators the observer may run on its own CPU for each observed position (its own
# copies of library engines, fresh hash: no access to the opponent's process or state).
SIMULATORS: list[Opponent] = [o for o in LIBRARY if o.kind == "stockfish" and "Skill Level" not in o.options]

# Reference analysis budgets (Stockfish 18 MultiPV) used as position features.
REF_BUDGETS = (1_000, 16_000, 128_000)
REF_MULTIPV = 8


def by_name(name: str) -> Opponent:
    for o in LIBRARY + HELD_OUT + [SPARRING]:
        if o.name == name:
            return o
    raise KeyError(name)
