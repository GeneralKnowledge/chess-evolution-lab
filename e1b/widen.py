"""Widen a Stockfish 18 small net (L1 128 -> 256/512) without changing what it computes.

The transformed features are pairwise products x[j] = a[j] * a[j + L1/2] per perspective.
Old column j (j < 64) goes to j, old column 64 + j to L1/2 + j, so every old product sits
at a known fc0 input. New columns are copies of old columns plus small integer noise (so
their products are non-zero and fc0 gets a gradient straight away), and every fc0 weight
reading a new product is zero: the wide net's integer evaluation equals the original's
exactly until training moves those weights. Hashes follow nnue_architecture.h.

python3 e1b/widen.py --net D1.nnue --width 256 --out W256-init.nnue [--seed 0 --noise 2]
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nnuec import sf18  # noqa: E402


def widen(net: sf18.Net, width: int, seed: int = 0, noise: int = 2) -> sf18.Net:
    if net.kind != "small" or net.l1 != 128:
        raise ValueError("expects Stockfish's 128-wide small net")
    if width not in sf18.SMALL_WIDTHS or width <= 128:
        raise ValueError(f"width must be one of {sf18.SMALL_WIDTHS[1:]}")
    rng = np.random.default_rng(seed)
    h0, h = net.l1 // 2, width // 2
    # source column (in the old net) of every new column
    src = np.empty(width, np.int64)
    for j in range(h):
        src[j] = j % h0
        src[h + j] = h0 + j % h0
    new = np.ones(width, bool)
    new[:h0] = False
    new[h:h + h0] = False
    out = net.copy()
    t, o = net.t, out.t
    for k, lo, hi in (("ft.psq", -32768, 32767), ("ft.bias", -32768, 32767)):
        w = t[k].astype(np.int64)[..., src]
        if noise:
            jit = rng.integers(-noise, noise + 1, size=w.shape)
            jit[..., ~new] = 0
            w = w + jit
        o[k] = np.clip(w, lo, hi).astype(np.int16)
    for s in range(sf18.LAYER_STACKS):
        w = t[f"s{s}.fc0.w"]                                  # (16, 128): [us 64 | them 64]
        nw = np.zeros((w.shape[0], width), np.int8)
        nw[:, :h0] = w[:, :h0]
        nw[:, h:h + h0] = w[:, h0:]
        o[f"s{s}.fc0.w"] = nw
    out.l1 = width
    out.net_hash, out.ft_hash, a = sf18.small_hashes(width)
    out.stack_hashes = [a] * sf18.LAYER_STACKS
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net", required=True)
    ap.add_argument("--width", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--noise", type=int, default=2)
    a = ap.parse_args()
    net = widen(sf18.load(a.net), a.width, a.seed, a.noise)
    print(sf18.save(net, a.out))


if __name__ == "__main__":
    main()
