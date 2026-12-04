# Undervisited Radar

[![bounty](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/noon-stucco7a/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/noon-stucco7a/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An offline forecaster for the make.fun bounty
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).
For each snapshot in `/input` it writes a ranked shortlist of the games
under 25,000 visits it expects to pass 100,000 visits within the next
30 days, likeliest first, to `/output`.

## Run

```
python3 main.py [/input] [/output]
```

Python 3.13, standard library only. The two directory arguments (or the
`INPUT_DIR` / `OUTPUT_DIR` environment variables) default to `/input`
and `/output`. Every `*.in` file in the input directory is answered with
a matching `*.out` file holding `{"ranked": [...]}`.

## Approach

The snapshots are simulated, so the model is tuned on the twelve public
practice snapshots rather than on real-world Roblox intuition.

**Projection.** For each eligible game, the active window (from the
first non-zero day; leading zeros are pre-release days) is winsorized
at 3.6x its median so one spike day cannot fake a breakout. The daily
growth factor is `exp(Theil-Sen slope of log(count + 1))` -- a median of
pairwise slopes, robust to single wild days -- clipped to
[0.926, 1.106]. The level is the median of the last three days, and the
projected gain compounds that level at the growth factor over 30 days.

**Staying power.** The projected total is ranked with a multiplier of
`exp(2.936 * favorites/visits + 0.104 * (avg_session_min - 15)/15)`,
and games with at most two days of history get a further `exp(-0.357)`
penalty: their slope says nothing yet, and most such launches fade.

**Week kind.** The kind of week is read off the platform as a whole,
via the median per-game ratio of the last three days to the first
three:

* median ratio >= 1.20 -- a viral week: growth runs hot, so the
  projected-total bar drops to 77,600 and up to ten games are listed;
* otherwise -- a quiet or normal week: the bar is 121,000 and at most
  five games are listed, because extra wrong picks cost more than
  extra long shots earn;
* a week where nothing breaks out is slower and weaker still: if the
  platform's second-half/first-half visit ratio is under 1.09 *and*
  the median per-game ratio is under 0.86, the answer is the empty
  list -- the only answer that scores on such a week.

**Determinism.** No randomness anywhere, and candidates are sorted by
(-score, id), so repeated runs write byte-identical output. A full
snapshot (340 games) takes well under a tenth of a second.

## Tuning

Constants were fitted by randomized search against the official
scoring formula on the twelve practice snapshots plus the brief's
example, then rounded to values that sit mid-range in the plateaus
that pass, so they are not knife-edge fits to the practice draws.

## Practice results

Scores under the published formula (bar 0.4 on every practice snapshot,
1.0 on the brief's example):

| case | kind | breakouts | score |
|------|------|-----------|-------|
| ex1  | example | 1  | 1.000 |
| p01  | quiet | 2  | 0.469 |
| p02  | quiet | 2  | 0.509 |
| p03  | quiet | 3  | 0.553 |
| p04  | normal | 5 | 0.509 |
| p05  | normal | 4 | 0.509 |
| p06  | normal | 7 | 0.417 |
| p07  | viral | 15 | 0.423 |
| p08  | viral | 14 | 0.791 |
| p09  | viral | 16 | 0.514 |
| p10  | none  | 0  | 1.000 (empty list) |
| p11  | none  | 0  | 1.000 (empty list) |
| p12  | none  | 0  | 1.000 (empty list) |

All thirteen public examples pass. The misses that remain are mostly
games that sat flat through the snapshot and ignited only inside the
30 days after it, which nothing in the snapshot shows.
