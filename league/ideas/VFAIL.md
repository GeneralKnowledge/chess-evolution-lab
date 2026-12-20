# Why V loses whole games: V1 / V2 / V3 (evaluation only, predeclared 2026-12-20 ~22:25Z)

The user asked for this at 22:19Z. U2 found that V decides isolated positions as well as D1, yet it
lost 53-100 Elo to D0 (D1 on the same binary). The question here is whether that is a
**trajectory** problem or a **decision** problem. We look for a repeatable failure signature
and do not change V. No new games are played: everything uses experiment 1's games (seeds
850001-2, both conditions). Nothing here is trained on.

Three hypotheses are tested:
- (a) position distribution: V steers games into positions it handles badly;
- (b) evaluation drift: errors accumulate over a game;
- (c) search inconsistency: incoherent evaluations of related positions mislead alpha-beta.

Units: all net evaluations are the raw small-net output (blend of psqt and positional),
converted to cp with SF18's material scaling and win-rate model. They are always taken from the
side to move, and negated when compared from the parent's view. The judge is SF18 at 20k nodes.

## V1: failure signature in V's lost games

- **E1 diagnosis of both sides.** It runs on V's losses and missed wins against D0 (V as "ours"),
  and, as the control, on D0's losses and missed wins against V (D0 as "ours"). These are the same
  games from the other side. It gives:
  - tactical / positional / endgame;
  - search vs evaluation;
  - horizon, history and instability;
  - motifs.
- **Added labels for each lost game**, taken from the judge curve from the loser's view:
  - **strategic drift**: the loser's eval falls by ≥ 150 cp in total over ≥ 8 of its own moves
    before the turning move, with no single move losing ≥ 100 cp;
  - **tactical blindness**: the turning move loses ≥ 200 cp and carries a tactic motif;
  - **opponent exploitation**: the same motif type recurs in ≥ 3 of the loser's games. This is
    reported as counts per motif, V vs D0.
- **Divergences.** At every V move in V-vs-D0 games, D1 makes a fresh choice (2048 nodes) and so
  does V. A divergence is a position where they differ. Its cost is judge(D1 move) − judge(V move).
  Costs are reported by phase and by the eventual game result, so that positions where V loses
  ground can be compared with positions where it plays normally.

## V2: evaluation consistency, V vs D1, same positions

There are 300 positions, 150 sampled from V-to-move and 150 from D0-to-move positions in the
V-vs-D0 games, with seed 850004 and plies 10-80, not in check.

- **Transition consistency**: for the played move when it is quiet (not a capture, check or
  promotion), |static(parent) + static(child)|. A plausible quiet move should barely change the
  evaluation. The median and 90th percentile are reported.
- **Sibling consistency**: over all quiet legal children of each parent, the net's static
  evaluation (parent view) is compared with the judge's score of each child:
  - Spearman rank correlation per parent;
  - within-parent residual spread: the standard deviation of net − judge after removing the
    parent's mean offset. A constant offset is harmless to alpha-beta; spread is not;
  - top-1 agreement.
- **Depth stability**: the net's own search score at depths 1-12, fresh each time:
  - mean |Δ score| between consecutive depths;
  - best-move changes;
  - sign flips;
  - |static − depth-12 score|.

## V3: cross-play at divergences, and the position distribution

- **Cross-play.** At each V1 divergence, both evaluators score both continuations: the child after
  V's move and the child after D1's move. Each does so statically and by its own 2048-node search,
  next to the judge. This separates:
  - "V believes its move is better and the judge disagrees" (a V evaluation error);
  - "D1's net would also prefer V's move" (shared belief, so a search/policy difference);
  - divergences where V's move is actually fine.
- **Distribution.** Positions with V to move from V-vs-SF18 games (V-steered) are compared with
  positions with D0 to move from D0-vs-SF18 games (D0-steered), against the same opponent: 300
  each, seed 850004. Both nets' static error against the judge (win-probability error) is measured
  on both sets. If (a) holds, V's error relative to D1's is larger on V-steered positions than on
  D0-steered ones.

## Reading

- Rates come with 95% Wilson intervals, and paired comparisons with sign tests.
- Hypothesis (c) is supported only if V is worse than D1 on sibling spread or depth stability
  with p < 0.05 (sign test over parents/positions).
- Hypothesis (a) is supported only if the V−D1 error gap differs between the two sets, with
  intervals that do not overlap.
- Hypothesis (b) is supported if V's losses show more strategic drift than D0's.
- Several can hold at once, and none may.
