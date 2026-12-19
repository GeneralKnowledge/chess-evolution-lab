# Provenance

Moved out of GeneralKnowledge/1060 (`experiments/chesslab/`, PR #60) with `git subtree split`, so the history
below is the original history with the directory prefix removed. Source commit: `230a10a809c03a7e117c903ed9468d64bf179c67`.
The original directory stays in 1060 until this repository's gates pass and the lab's thread switches over.

## What changed in the move (Stage 5 commit)

| Change | Why |
|---|---|
| `nnuec/quant.py`, `mixed.py`, `pack.py`, `qat.py`, `leb128.py`, `evolve.py` removed; importers use `compression_core.quantization`, `.mixed_precision`, `.packing.nqc1`, `.qat`, `.packing.leb128` and `evolution_core.populations.nsga2` | Same code, now in the cores (golden tests against verbatim copies of these files there) |
| `pcl/` removed; importers use `evolution_core.populations.lab` and `evolution_core.resources` | Same funnel; the chess changes made after the first copy (job resume, 063ef8b; `FINAL_SEEDS` reserved, 2d17f72) were ported into evolution-core first |
| `nnuec/` keeps `sf18.py` and `wasm.py` | Stockfish-specific, GPL side; stays in the lab |
| `requirements.txt` (new) pins both cores to commits; `setup.sh` installs it | Re-pin to `v0.1.0` tags once they exist |
| CI recovers the SF18 nets from npm at run time and runs every test, including the real round trip | Nets are never committed |
| `LICENSE` (GPL-3.0-or-later, on main), this file, README install section | Licence decision 2026-12-19 |

## Licences

GPL-3.0-or-later: the Stockfish 18 patch (`patches/`), `nnuec/sf18.py` and `e1b/smallnet.py` (written from Stockfish
sources), and python-chess (imported by e1/e1b). Other dependencies: numpy (BSD-3), evolution-core and
compression-core (MIT, used as libraries; nothing Stockfish-related was moved into them), fastchess (MIT, built
by setup.sh outside the repo), UHO book (CC0, downloaded by setup.sh). Never committed: Stockfish nets, compressed
nets, binaries, the book.

## Gates (cloud CPU, before = 1060 at 230a10a)

| Gate | Before (1060 copy) | After (this repo, cores from pinned commits) |
|---|---|---|
| Lab tests with the real SF18 small net (`CHESSLAB_SMALL_NET`) | 57 passed | 57 passed |
| E1 variants built on the real small net (K0, K2, K3, Kt, M1, K3s): SHA-256 of the Stockfish net and of the NQC1 container, container -> net round trip | reference | identical for all six; K0 re-serialises to `nn-37f18f62d772` |
| Patched Stockfish 18, fresh clone + full build by `setup.sh` | n/a | bench 2050811 |
| One-pair smoke match (K0 vs K2, small net, 20k nodes, fastchess) | n/a | 2 games played, result parsed |

In this cloud session `setup.sh`'s book download (raw GitHub URL) was refused by the session's proxy, so the
UHO book was fetched with a sparse `git clone` of official-stockfish/books instead; the script itself is unchanged.

## History map (this repo -> 1060)

| Here | 1060 | Date | Subject |
|---|---|---|---|
| 91ef5a8 | a68759c | 2026-12-19 | chesslab E1: Stockfish 18 NNUE compression lab (format, quantisers, match + eval harness, ... |
| 0332062 | 4d88102 | 2026-12-19 | chesslab: Tailscale page server, first small-net results page |
| 436265f | e3233bd | 2026-12-19 | chesslab: fix site pathspec in serve_tailscale.sh |
| d150440 | 1c95577 | 2026-12-19 | chesslab: run git archive from repo top in serve_tailscale.sh |
| 486ed79 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| fa7c9d1 | c0abb40 | 2026-12-19 | chesslab: describe K3s/U1/U2 on the page |
| 97f12e3 | d4bea33 | 2026-12-19 | chesslab: QAT helpers, exact PyTorch model of the SF18 small net, padded groups |
| b8f5896 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| cf669a6 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| c2ce73a | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 4b69555 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| e2fc011 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 3577367 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| de2acad | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 613f701 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 7cef35b | d4cc45f | 2026-12-19 | chesslab: tiered QAT distillation, prebuilt nets in the driver, phone-friendly table |
| ee1d2e7 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| af9c60b | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 6030e83 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 7d52ed8 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 1647e26 | c1e4f12 | 2026-12-19 | chesslab: findings section on the results page |
| b1a2c73 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 5ec2056 | 0113aaf | 2026-12-19 | chesslab: pool repeated matches per variant on the page; round-2 findings |
| 0b80a6a | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 0940a25 | 15fe175 | 2026-12-19 | chesslab: evolutionary compression search (generic NSGA-II engine + SF18 small-net adapter... |
| 8c37613 | f289a8e | 2026-12-19 | chesslab: exact pack -> unpack -> Stockfish round trip |
| def4d9d | 603918a | 2026-12-19 | chesslab: whole-game val split, phase balance, check positions, sensitivity map, decision ... |
| db32d0f | 8846ec7 | 2026-12-19 | chesslab: Parallel Compression Lab (concurrency benchmark, job queue, elimination funnel, ... |
| 9dc69c0 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 24e3718 | f0950b3 | 2026-12-19 | chesslab: results page shows the lab funnel, sensitivity and decision-test findings |
| 7b28b8f | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 86af51c | 063ef8b | 2026-12-19 | chesslab: Stockfish patch adds a phase specialist net (EvalFileSmall2, CHESSLAB_SPLIT); la... |
| 56cc7e1 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 0051757 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 836a50d | 5e5a42d | 2026-12-19 | chesslab: E2 gate 1 training support (big-net teacher, piece-range training, staged init, ... |
| 1ef23bb | 8a51cad | 2026-12-19 | chesslab: freeze E1 confirmation inputs (dataset, net and training-data hashes, finalists,... |
| 9bfa313 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| eddf2e4 | cda7e4b | 2026-12-19 | chesslab: predeclare the E1 confirmation protocol (primary comparison per budget, per-seed... |
| 9d9101e | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 465573a | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 18c7dd9 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| fa200bf | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 785d15b | e883e82 | 2026-12-19 | chesslab: e1/pgnloss.py loss attribution (turn vs decisive phase, flags search/ranking/eva... |
| 28985b6 | 2d17f72 | 2026-12-19 | chesslab: pgnloss turn_move = board move number |
| 3c956f8 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 946ee86 | 6571c06 | 2026-12-19 | chesslab: e1/confirm_report.py (per-seed + pooled per frozen protocol, phase metrics, rank... |
| 704921f | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 85cec2f | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| eb0b370 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 572ff92 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 9236e80 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| fdc3634 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| bd0ea24 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| d8f8f72 | c53ab4e | 2026-12-19 | chesslab: confirm report states how intervals and the primary test are computed |
| 976eeb7 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| db7fbb2 | 6fb4be6 | 2026-12-19 | chesslab: predeclare E1 budget ladder (1.75-2.9 MB, non-inferiority -20 Elo) and distilled... |
| 1692d83 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 6223a19 | 603deb9 | 2026-12-19 | chesslab: ladder plan amendment (before any game): distillation match book excludes traini... |
| cb5a931 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 0739821 | d4ed36b | 2026-12-19 | chesslab: ladder plan times corrected to actual commit times |
| e917c76 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| c88eee4 | 47c7319 | 2026-12-19 | chesslab: E1 confirmation results (14 finalists, seeds 100001-2, per seed + pooled, rank c... |
| 3ce8f2d | 9a3b870 | 2026-12-19 | chesslab: site shows reserved-seed confirmation (per seed, pooled, verdicts) and updated f... |
| b849540 | 230a10a | 2026-12-19 | chesslab: update E1 results page |

## Checksums at extraction (results, seeds, checkpoints)

SHA-256 of every result, reference, checkpoint and seed file as it was at `230a10a`.
`sha256sum -c` against this block (paths relative to the repo root) shows whether any have changed.

```
40ad3134fc4d3d37d0344b431b69445e9ef77f3c13629cd030a440026e613724  patches/sf18-chesslab.patch
0e22080f25d1114df844ae35b2eae1e801ba80f6042b536d467fe7fe01b41962  results/e1-confirm-freeze.json
7ef1fb8149686a5c1c58d72ba5bba1158ac29489c0112510bdf81f044a1908ff  results/e1-confirm.json
ccc9988d60c393979215b37911c995fc0349d7cf4f2478a11aafd4b05aa266eb  results/e1-confirm.md
72174c638d47131682e94c922d0bb537f8c75c8a16f5d33ecf017e3471fe3958  results/e1-ladder-plan.json
8ed7c9ba6d18c370c03c74b008f2f16afdd8c8945a331508a0d6d96a4b72d08f  site/index.html
54ac20c01bfd3a47b3f8bc5d0fd587887145ff4d99f07efa9b8fd4a3a3428fab  site/results.json
```
