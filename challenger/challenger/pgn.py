"""Read fastchess PGN output into game records (no chess library needed)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

TAG = re.compile(r'^\[(\w+) "(.*)"\]\s*$')
MOVE = re.compile(r'(?:\d+\.(?:\.\.)?\s*)?([^\s{}()]+)\s*\{([^}]*)\}')
EVAL = re.compile(r'^\s*([+-]?(?:M?\d+(?:\.\d+)?))/(\d+)')


@dataclass
class Game:
    tags: dict
    moves: list = field(default_factory=list)      # [(san, comment)]
    text: str = ""

    @property
    def round(self) -> int:
        return int(self.tags.get("Round", "0").split(".")[0])

    @property
    def white(self) -> str:
        return self.tags["White"]

    @property
    def black(self) -> str:
        return self.tags["Black"]

    @property
    def result(self) -> str:
        return self.tags.get("Result", "*")

    @property
    def fen(self) -> str | None:
        return self.tags.get("FEN")

    def score_for(self, name: str) -> float | None:
        r = self.result
        if r == "1/2-1/2":
            return 0.5
        if r not in ("1-0", "0-1"):
            return None
        white_won = r == "1-0"
        if name == self.white:
            return 1.0 if white_won else 0.0
        if name == self.black:
            return 0.0 if white_won else 1.0
        raise KeyError(f"{name} did not play this game")

    def evals(self):
        """[(ply_index, mover_is_white, score_cp_from_mover_view or None, depth)] from fastchess comments.
        Mate scores become +/-100000 - n."""
        start_white = self.fen is None or self.fen.split()[1] == "w"
        out = []
        for i, (_, c) in enumerate(self.moves):
            m = EVAL.match(c)
            white = (i % 2 == 0) == start_white
            if not m:
                out.append((i, white, None, None))
                continue
            s = m.group(1)
            if "M" in s:
                n = int(s.replace("M", "").replace("+", "").replace("-", "") or 0)
                cp = (100000 - n) * (-1 if s.startswith("-") else 1)
            else:
                cp = round(float(s) * 100)
            out.append((i, white, cp, int(m.group(2))))
        return out


def read(path: str) -> list[Game]:
    games, cur, buf = [], None, []
    in_moves = False

    def flush():
        if cur is not None:
            body = "".join(x for x in buf if not x.startswith("["))
            cur.moves = MOVE.findall(body)
            cur.text = "".join(buf)
            games.append(cur)

    with open(path) as f:
        for line in f:
            m = TAG.match(line)
            if m and (cur is None or in_moves):
                flush()
                cur, buf, in_moves = Game({}), [], False
            if m:
                cur.tags[m.group(1)] = m.group(2)
            elif line.strip():
                in_moves = True
            buf.append(line)
    flush()
    return games
