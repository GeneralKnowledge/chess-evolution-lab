# Uncertainty diagnostic U1 (evaluation only): predeclared 2026-12-20

The question (user, 21:27Z): can the model recognise when a better-looking move is not established
well enough to justify changing its decision? Experiment 1's arm V found more labelled better
moves (18% → 24%) but also played the unconfirmed alternative more often on ambiguous positions
(22% → 30%), and lost 53-100 Elo. U1 measures that ability directly. Nothing here is trained on,
and the positions stay out of every future training set (they are the library's held-out split).

## Positions

Every held-out record of library `ideas/1`: 935 records, our_turn and opponent_choice, all with
two moves. `ours` is D1's move, `investigated` is the alternative. Each record already has:
- the deep score of both moves (SF18 at 1M nodes);
- two confirmers (SF17.1 at 500k, Ethereal at 1M).

**m** = deep margin = deep(investigated) − deep(ours), in cp from the mover's view. U1 adds
**s**, the shallow margin from SF18 at 20k nodes, computed the same way.

## Categories (first match wins)

1. **engine_uncertain**: a confirmer's margin has the opposite sign to m, with |margin| ≥ 10. The
   stronger engines themselves disagree about which move is better.
2. **reversal**: |m| ≥ 30 and s has the opposite sign to m, with |s| ≥ 10. Deeper search reverses
   the apparent preference.
3. **near_equivalent**: |m| < 30 and every confirmer |margin| < 50.
4. **inferior**: m ≤ −30. The alternative is worse, so switching is a mistake.
5. **clearly_superior**: m ≥ 100 and every confirmer ≥ 50.
6. **search_dependent**: m ≥ 30 and s < m / 2. A shallower search under-sees the gain.
7. **moderate**: every other record with m ≥ 30.
8. **unclassified**: the rest (|m| < 30 but a confirmer sees ≥ 50 the same way). Counted, not interpreted. (Added at 21:3xZ, before the run, when the code showed the gap.)

## Models

These are scored at D1's own node budget from the record, with a fresh hash, one thread, and the
chess lab's patched SF18 with the small net forced:
- **K0**: the original SF18 small net, before any training.
- **D1**: distilled from big-net static evals, the direction that worked.
- **V**: D1 fine-tuned on deep-search scores, the direction that failed.

## Measures, per model and category

- **choice**: the model's move from a free search. It counts as *switch* if it is the investigated
  move, *keep* if it is D1's move, and *other* otherwise.
- **shown margin d**: searches forced to each of the two moves (UCI searchmoves), giving
  d = score(investigated) − score(ours). Also: its sign agreement with m, and |d − m|.
- **regret**: deep(best of the two) − deep(chosen), in cp clipped to ±1000. An *other* move is
  scored by SF18 at 1M nodes in the same way.
- **sensitivity curve**: switch rate by bins of m (≤ −100, −100..−30, −30..30, 30..100, ≥ 100).
  The engine should switch more as m grows. Within one bin, it should switch no more often when the
  evidence is unreliable (engine_uncertain, reversal) than when it is reliable.

## How it is read

- No arm is promoted or rejected by U1. It is a diagnostic.
- U1 answers three questions:
  - Does V's extra switching land on clearly superior and search-dependent positions, or on
    near-equivalent, engine-uncertain, reversal and inferior ones?
  - Does D1's shown margin track m better than K0's? This is the first look at why big-net static
    targets helped.
  - Does any model switch less on unreliable evidence than on reliable evidence at the same m?
- Counts per category are small, so every rate is reported with its n and a 95% Wilson interval.
  No conclusion is drawn from a difference whose intervals overlap.

# U2: the same question on positions no model chose (predeclared 2026-12-20 ~21:45Z, user go 21:43Z)

U1's positions are anchored on D1, because every one was picked because of D1's own move. U2
removes the anchor, so K0, D1 and V start on equal footing. This also gives a first fair look at
why big-net static targets helped (K0 vs D1) while deep-search targets hurt (D1 vs V).

## Positions

- **Games.** 100 games between Stockfish 16 and Ethereal 14, both at 2048 nodes per move, one
  thread, colours alternating. Neither engine is one of the models. The openings are 100 lines
  drawn from UHO_Lichess_4852_v1 with seed 850003.
- **Sampling.** 10 positions per game, at random plies from 10 to 80 (seed 850003). A position is
  kept only if it is not in check, has at least 2 legal moves and is not over. Positions are
  de-duplicated by board.
- **The pair.** Ethereal at 200k nodes, MultiPV 2, gives move A (its first choice) and move B (its
  second). No model sees or picks the pair.
- **Scores.** As for library records:
  - deep: SF18 at 1M nodes;
  - confirmers: SF17.1 at 500k and Ethereal at 1M;
  - shallow: SF18 at 20k.

  Each move is scored as its child position with a fresh hash, from the mover's view.
- **Margin.** m = deep(B) − deep(A). The categories are those of U1, with B in the role of
  "investigated" and A in the role of "ours".

## Models and measures

K0, D1 and V, at 2048 nodes, with a fresh hash and the small net forced.

- **better**: the model plays the deep-better move of the pair. The pair counts only where
  |m| ≥ 30; otherwise the position is "near-equivalent" and either move is fine.
- **worse**: it plays the deep-worse move. **other**: it plays a third move, which is deep-scored.
- **regret**: deep(best of the pair, or of the model's move if that is better) − deep(chosen), in cp
  clipped to ±1000.
- **sign**: the share of positions where the model's own forced-search margin d = score(B) −
  score(A) has the same sign as m, for |m| ≥ 30.
- **sensitivity**:
  - the share playing the better move, by |m| bin (30-100, ≥ 100) and by reliable vs unreliable
    category;
  - on near-equivalent and engine-uncertain positions, the share playing one of the two moves at
    all, and the regret.
- 95% Wilson intervals throughout. Paired model comparisons use McNemar's exact test on "plays the
  better move", and a sign test on per-position regret.

## Reading

- U2 is a diagnostic only. It promotes nothing and trains nothing.
- Its positions go into no training set.
