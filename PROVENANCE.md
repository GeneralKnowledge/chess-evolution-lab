# Provenance

Moved out of GeneralKnowledge/1060 (`experiments/chesslab/`, PR #60) with `git subtree split`, so the history
below is the original history with the directory prefix removed. Source commit: `2e9acdf38eb6558048da761d37cbcc0c87f0f289`.
The original directory stays in 1060 until this repository's gates pass and the lab's thread switches over.

## What changed in the move (Stage 5 commit)

| Change | Why |
|---|---|
| `nnuec/quant.py`, `mixed.py`, `pack.py`, `qat.py`, `leb128.py`, `evolve.py` removed; importers use `compression_core.quantization`, `.mixed_precision`, `.packing.nqc1`, `.qat`, `.packing.leb128` and `evolution_core.populations.nsga2` | Same code, now in the cores (golden tests against verbatim copies of these files there) |
| `nnuec/deploy.py` (NQD1 deployment tier) removed; importers (`e1b/deploy_sf.py`, `e1b/soup.py`, `tests/test_deploy.py`) use `compression_core.packing.nqd1` | Moved into compression-core with golden tests (identical row encoding, file bytes and decode) |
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

## Gates (cloud CPU, before = 1060 at 2e9acdf; first move 230a10a)

| Gate | Before (1060 copy) | After (this repo, cores from pinned commits) |
|---|---|---|
| Lab tests with the real SF18 small net (`CHESSLAB_SMALL_NET`) | 85 passed | 85 passed |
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
| 486ed79 | f5f10c2 | 2026-12-19 | chesslab: update E1 results page |
| fa7c9d1 | c0abb40 | 2026-12-19 | chesslab: describe K3s/U1/U2 on the page |
| 97f12e3 | d4bea33 | 2026-12-19 | chesslab: QAT helpers, exact PyTorch model of the SF18 small net, padded groups |
| b8f5896 | 7648b25 | 2026-12-19 | chesslab: update E1 results page |
| cf669a6 | f62d58e | 2026-12-19 | chesslab: update E1 results page |
| c2ce73a | 4346250 | 2026-12-19 | chesslab: update E1 results page |
| 4b69555 | 0110060 | 2026-12-19 | chesslab: update E1 results page |
| e2fc011 | edbfaa8 | 2026-12-19 | chesslab: update E1 results page |
| 3577367 | e85c6ed | 2026-12-19 | chesslab: update E1 results page |
| de2acad | 46c74fe | 2026-12-19 | chesslab: update E1 results page |
| 613f701 | fdb36c9 | 2026-12-19 | chesslab: update E1 results page |
| 7cef35b | d4cc45f | 2026-12-19 | chesslab: tiered QAT distillation, prebuilt nets in the driver, phone-friendly table |
| ee1d2e7 | ef58186 | 2026-12-19 | chesslab: update E1 results page |
| af9c60b | 22a29f7 | 2026-12-19 | chesslab: update E1 results page |
| 6030e83 | a3ab53e | 2026-12-19 | chesslab: update E1 results page |
| 7d52ed8 | 19a78cc | 2026-12-19 | chesslab: update E1 results page |
| 1647e26 | c1e4f12 | 2026-12-19 | chesslab: findings section on the results page |
| b1a2c73 | 60f23a9 | 2026-12-19 | chesslab: update E1 results page |
| 5ec2056 | 0113aaf | 2026-12-19 | chesslab: pool repeated matches per variant on the page; round-2 findings |
| 0b80a6a | 7b4d262 | 2026-12-19 | chesslab: update E1 results page |
| 0940a25 | 15fe175 | 2026-12-19 | chesslab: evolutionary compression search (generic NSGA-II engine + SF18 small-net adapter... |
| 8c37613 | f289a8e | 2026-12-19 | chesslab: exact pack -> unpack -> Stockfish round trip |
| def4d9d | 603918a | 2026-12-19 | chesslab: whole-game val split, phase balance, check positions, sensitivity map, decision ... |
| db32d0f | 8846ec7 | 2026-12-19 | chesslab: Parallel Compression Lab (concurrency benchmark, job queue, elimination funnel, ... |
| 9dc69c0 | d64429f | 2026-12-19 | chesslab: update E1 results page |
| 24e3718 | f0950b3 | 2026-12-19 | chesslab: results page shows the lab funnel, sensitivity and decision-test findings |
| 7b28b8f | 785c812 | 2026-12-19 | chesslab: update E1 results page |
| 86af51c | 063ef8b | 2026-12-19 | chesslab: Stockfish patch adds a phase specialist net (EvalFileSmall2, CHESSLAB_SPLIT); la... |
| 56cc7e1 | be60f38 | 2026-12-19 | chesslab: update E1 results page |
| 0051757 | a3d202e | 2026-12-19 | chesslab: update E1 results page |
| 836a50d | 5e5a42d | 2026-12-19 | chesslab: E2 gate 1 training support (big-net teacher, piece-range training, staged init, ... |
| 1ef23bb | 8a51cad | 2026-12-19 | chesslab: freeze E1 confirmation inputs (dataset, net and training-data hashes, finalists,... |
| 9bfa313 | f9f3203 | 2026-12-19 | chesslab: update E1 results page |
| eddf2e4 | cda7e4b | 2026-12-19 | chesslab: predeclare the E1 confirmation protocol (primary comparison per budget, per-seed... |
| 9d9101e | 78a9b2d | 2026-12-19 | chesslab: update E1 results page |
| 465573a | 68bdaeb | 2026-12-19 | chesslab: update E1 results page |
| 18c7dd9 | 61b8a37 | 2026-12-19 | chesslab: update E1 results page |
| fa200bf | 2e92762 | 2026-12-19 | chesslab: update E1 results page |
| 785d15b | e883e82 | 2026-12-19 | chesslab: e1/pgnloss.py loss attribution (turn vs decisive phase, flags search/ranking/eva... |
| 28985b6 | 2d17f72 | 2026-12-19 | chesslab: pgnloss turn_move = board move number |
| 3c956f8 | 46222dc | 2026-12-19 | chesslab: update E1 results page |
| 946ee86 | 6571c06 | 2026-12-19 | chesslab: e1/confirm_report.py (per-seed + pooled per frozen protocol, phase metrics, rank... |
| 704921f | ccd26e6 | 2026-12-19 | chesslab: update E1 results page |
| 85cec2f | 083f31c | 2026-12-19 | chesslab: update E1 results page |
| eb0b370 | 5c47c1e | 2026-12-19 | chesslab: update E1 results page |
| 572ff92 | 12b44aa | 2026-12-19 | chesslab: update E1 results page |
| 9236e80 | c513303 | 2026-12-19 | chesslab: update E1 results page |
| fdc3634 | b6d5f89 | 2026-12-19 | chesslab: update E1 results page |
| bd0ea24 | ba993bb | 2026-12-19 | chesslab: update E1 results page |
| d8f8f72 | c53ab4e | 2026-12-19 | chesslab: confirm report states how intervals and the primary test are computed |
| 976eeb7 | 57992d1 | 2026-12-19 | chesslab: update E1 results page |
| db7fbb2 | 6fb4be6 | 2026-12-19 | chesslab: predeclare E1 budget ladder (1.75-2.9 MB, non-inferiority -20 Elo) and distilled... |
| 1692d83 | f924f96 | 2026-12-19 | chesslab: update E1 results page |
| 6223a19 | 603deb9 | 2026-12-19 | chesslab: ladder plan amendment (before any game): distillation match book excludes traini... |
| cb5a931 | a667e85 | 2026-12-19 | chesslab: update E1 results page |
| 0739821 | d4ed36b | 2026-12-19 | chesslab: ladder plan times corrected to actual commit times |
| e917c76 | 8d50565 | 2026-12-19 | chesslab: update E1 results page |
| c88eee4 | 47c7319 | 2026-12-19 | chesslab: E1 confirmation results (14 finalists, seeds 100001-2, per seed + pooled, rank c... |
| 3ce8f2d | 9a3b870 | 2026-12-19 | chesslab: site shows reserved-seed confirmation (per seed, pooled, verdicts) and updated f... |
| b849540 | 230a10a | 2026-12-19 | chesslab: update E1 results page |
| 184e9e3 | 9114954 | 2026-12-19 | chesslab: E1 loss attribution sample (96 confirmation losses, diagnostic only) |
| 0d6cf26 | 124175c | 2026-12-19 | chesslab: update E1 results page |
| 9a3e290 | feb5816 | 2026-12-19 | chesslab: e1b/search_labels.py teacher-control targets (original small net's own search sc... |
| 52a1248 | 7a97235 | 2026-12-19 | chesslab: predeclare teacher control C1 (search-score teacher, D1 vs C1 on seeds 500001-2) |
| 71dcdf3 | 1f3cff1 | 2026-12-19 | chesslab: update E1 results page |
| f2c8005 | 276c08b | 2026-12-19 | chesslab: update E1 results page |
| c17d06e | a8c87ca | 2026-12-19 | chesslab: update E1 results page |
| 69ea65c | 1c67a43 | 2026-12-19 | chesslab: update E1 results page |
| d41c62c | 22eb759 | 2026-12-19 | chesslab: update E1 results page |
| d2a2a5a | 33e74e8 | 2026-12-19 | chesslab: update E1 results page |
| a2ce0ce | df29694 | 2026-12-19 | chesslab: D1 vs original result (+54 +/- 13 pooled, gate passed) |
| 0bce03f | c2e01e7 | 2026-12-19 | chesslab: update E1 results page |
| 2b0262d | 6523f78 | 2026-12-19 | chesslab: update E1 results page |
| bcb8be3 | be5be53 | 2026-12-19 | chesslab: update E1 results page |
| e9eab3e | b7135c0 | 2026-12-19 | chesslab: update E1 results page |
| 9d2d38b | 82c695e | 2026-12-19 | chesslab: update E1 results page |
| a5778c0 | 84c88e6 | 2026-12-19 | chesslab: update E1 results page |
| 6952590 | 38a9746 | 2026-12-19 | chesslab: update E1 results page |
| ea9ee8c | b6bbe05 | 2026-12-19 | chesslab: update E1 results page |
| 6e50f62 | c650503 | 2026-12-19 | chesslab: update E1 results page |
| d9c780e | 0109472 | 2026-12-19 | chesslab: D1 vs teacher control C1 (+114 +/- 13 pooled, both seeds positive) |
| 4b1ac0f | 6d6513e | 2026-12-19 | chesslab: update E1 results page |
| 6f84ede | 568bf5e | 2026-12-19 | chesslab: predeclare low-bit student programme (QAT from D1: INT8/INT4/ternary/hybrid 1 MB... |
| d2021cc | 52d73f4 | 2026-12-19 | chesslab: student plan amendment (before any game): no-QAT twins, read-only D1 parent, dep... |
| 3e77c23 | 282907c | 2026-12-19 | chesslab: update E1 results page |
| a0c01c7 | b2c277f | 2026-12-20 | chesslab: update E1 results page |
| cf465ba | 8978c58 | 2026-12-20 | chesslab: e1b/soup.py weight interpolation/extrapolation/soups; train.py --order-seed |
| 968fae3 | 3707da1 | 2026-12-20 | chesslab: update E1 results page |
| 6a51826 | f5eefe7 | 2026-12-20 | chesslab: predeclare weight-averaging test (X125 extrapolation, D1+D1b soup vs D1, seeds 7... |
| 69abe2c | d2aa2a7 | 2026-12-20 | chesslab: update E1 results page |
| 61431be | 087e554 | 2026-12-20 | E1: C1 vs original result (control is weaker than original) |
| 90b3278 | 16ecd3e | 2026-12-20 | chesslab: update E1 results page |
| f763241 | 00d26bf | 2026-12-20 | R1: NQD1 deployment tier (aligned packed rows, bit-exact decode rule) |
| 98a1fe8 | 3db8a1f | 2026-12-20 | chesslab: update E1 results page |
| 99b867e | 4c40754 | 2026-12-20 | chesslab: update E1 results page |
| a280152 | a63ec9c | 2026-12-20 | chesslab: update E1 results page |
| 9c5da97 | d27bf08 | 2026-12-20 | chesslab: update E1 results page |
| 7b8bd22 | 62b7e7e | 2026-12-20 | chesslab: update E1 results page |
| 6797eb1 | 965b2e2 | 2026-12-20 | chesslab: update E1 results page |
| fbbdf00 | ccd7b46 | 2026-12-20 | chesslab: update E1 results page |
| f67712c | f7c54bb | 2026-12-20 | chesslab: update E1 results page |
| af6ae1e | 849af6a | 2026-12-20 | chesslab: update E1 results page |
| 1a43061 | 9657e05 | 2026-12-20 | chesslab: update E1 results page |
| e9a8608 | 6a0e4de | 2026-12-20 | chesslab: update E1 results page |
| 22567ed | 0c89c36 | 2026-12-20 | chesslab: update E1 results page |
| dff6cce | ffef69b | 2026-12-20 | chesslab: update E1 results page |
| e76429e | f02ee2a | 2026-12-20 | chesslab: update E1 results page |
| 5f38fa9 | 87970ae | 2026-12-20 | chesslab: update E1 results page |
| 84dbef4 | 8579bcd | 2026-12-20 | chesslab: update E1 results page |
| 8c92099 | b37cbcc | 2026-12-20 | chesslab: update E1 results page |
| 2ceeba0 | 53ea436 | 2026-12-20 | chesslab: update E1 results page |
| 46b33ea | d6f308d | 2026-12-20 | E1 ladder confirmation report (1.75-2.9 MB, non-inferiority -20, Holm) |
| f20e4ba | 06776fd | 2026-12-20 | chesslab: update E1 results page |
| 1d748af | 7c81322 | 2026-12-20 | chesslab: update E1 results page |
| 7e94e3e | b89d1cd | 2026-12-20 | chesslab: update E1 results page |
| deb48e7 | 77c4883 | 2026-12-20 | chesslab: update E1 results page |
| e65f580 | f7c1946 | 2026-12-20 | chesslab: update E1 results page |
| f1d807a | 87f4077 | 2026-12-20 | chesslab: update E1 results page |
| 8702ec3 | e56604c | 2026-12-20 | chesslab: update E1 results page |
| 1393060 | f5efbd5 | 2026-12-20 | chesslab: update E1 results page |
| a3adb63 | 9a0e4ef | 2026-12-20 | chesslab: update E1 results page |
| 06fa1fc | 90d64e1 | 2026-12-20 | E1 weight-averaging result: X125 weaker than D1, soup no change |
| 9767b86 | 4a1cf00 | 2026-12-20 | chesslab: update E1 results page |
| 5e7002b | 9b31517 | 2026-12-20 | chesslab: update E1 results page |
| 6cc0b46 | 914ae32 | 2026-12-20 | chesslab: update E1 results page |
| c5c96c4 | b1f7967 | 2026-12-20 | chesslab: update E1 results page |
| 04a3a9e | 7f975d7 | 2026-12-20 | chesslab: update E1 results page |
| c12f94d | 68f3cc5 | 2026-12-20 | chesslab: update E1 results page |
| 7840556 | 81720fa | 2026-12-20 | chesslab: update E1 results page |
| 17940cb | 3e44dc9 | 2026-12-20 | E1 low-bit students: confirmation report (10 candidates, Holm, QAT effect) |
| 54f124b | 2e9acdf | 2026-12-20 | chesslab: update E1 results page |

## Checksums at extraction (results, seeds, checkpoints)

SHA-256 of every result, reference, checkpoint and seed file as it was at `2e9acdf`.
`sha256sum -c` against this block (paths relative to the repo root) shows whether any have changed.

```
40ad3134fc4d3d37d0344b431b69445e9ef77f3c13629cd030a440026e613724  patches/sf18-chesslab.patch
0e22080f25d1114df844ae35b2eae1e801ba80f6042b536d467fe7fe01b41962  results/e1-confirm-freeze.json
7ef1fb8149686a5c1c58d72ba5bba1158ac29489c0112510bdf81f044a1908ff  results/e1-confirm.json
ccc9988d60c393979215b37911c995fc0349d7cf4f2478a11aafd4b05aa266eb  results/e1-confirm.md
e2cc8a1c329317323773e49803055f6ced89b557b25f51f32d8736dbf7314b22  results/e1-deploy-r1.json
9dc86dcfdf67980a007adbab4502ad0cc67c2753976c3d7c678badf9c370a59a  results/e1-distill-control.json
11bf6a683d9aef1506b14e32558611cb50668b0f19cb548a6244c18d704e3884  results/e1-distill-d1.json
f2247bd1d33b052aecbc70e51030865455b5bc057baeb4a896c05ba0d442ed78  results/e1-ladder-plan.json
f6d3197cc600e1f7927b27d33655b73c0c5a2ff88ba86ce46a358566f8391299  results/e1-ladder.json
e6cd5bd2ac47b374fbce1090003bbfd4e89c3d29f4f0424cdc9f34702804f006  results/e1-ladder.md
7eaa3057c7453069860ed2959974eb84058e7f65a6b24bb55465b8ef656ad92a  results/e1-loss-sample.json
3fc56b836e552d01cbb15446ffb644196dc19cf319106063561c4a1a8782e24e  results/e1-soup-plan.json
82fcccb53ea48d543322fdb05e63540a4d2aad95c5bc6202a63e7fdf4c6d8144  results/e1-soup.json
5e4860bad6397e72b4ee5c9dd6817e83f4a131b7fc108277fa9772a9cd5965d9  results/e1-student-plan.json
4c33f27d2dc737a1b7d7d62ab6a07e0749b56a042c02e3164fc0ad754438eb9b  results/e1-students.json
5cb94f5e0baf68ef6c53739035ca4ee3747baf1b3858cd67616fec193829e926  results/e1-students.md
1baafc3ffd9aaa602c0d0b12a6d7d1e4b2b9a5030f98b7051377dfed187e7573  site/index.html
54ac20c01bfd3a47b3f8bc5d0fd587887145ff4d99f07efa9b8fd4a3a3428fab  site/results.json
```
