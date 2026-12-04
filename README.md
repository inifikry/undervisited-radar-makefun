[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![make.fun · rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/inifikry/undervisited-radar-makefun/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![make.fun · reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/inifikry/undervisited-radar-makefun/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar: Rank the Next Roblox Breakout

A Python 3.13 program that reads one Roblox game snapshot and writes a
ranked list of at most 10 eligible games (under 25,000 visits) predicted
to pass 100,000 visits within the next 30 days, most likely first.

## Run

The grader runs it once per test case: it reads `/input/<id>.in` and the
program writes its answer to `/output/<id>.out`. For local testing the
input and output paths can also be passed explicitly:

```
python3 main.py [input.json] [output.json]
```

Pure standard library, deterministic (two runs write identical bytes),
no network, about 0.05 s per snapshot (cap is 2 s).

## How it works

1. **Spike-robust growth signals.** For each game the recent daily rate
   and the daily log-growth slope are estimated from its 14 daily counts,
   ignoring one-day spikes. A game is a spike-and-fade (and scores zero)
   when one day jumps >= 2.5x over the previous day, or when its peak day
   is followed by a collapse to under 45% of the peak. In the 12 public
   practice snapshots no game with such a spike ever broke out.
2. **Projected 30-day visits.** A linear model (fitted on the 12 practice
   snapshots) predicts log10 of a game's visits over the next 30 days from
   its rate, its slope, its favorites share, average session length, age,
   and the platform drift of the week. The slope is shrunk when only a
   few nonzero days were seen, so a 2-day-old launch cannot claim a huge
   growth rate from two noisy points.
3. **Breakout probability.** The probability is the normal CDF of
   (predicted log gain - log need) / 0.30, where need = 100,000 - visits.
4. **Week type and list length.** The week is classified from the
   platform drift and the median 7-day log slope of eligible games. A
   week with almost no drift and no median growth is a no-breakout week
   and gets an empty list (any pick scores 0 there). Quiet weeks list at
   most 3, normal weeks at most 6, viral weeks 10, following the expected
   number of breakouts, because the score's denominator grows with the
   list length.

## Dev results (kit checker, all 13 public examples)

| case | score | bar | result |
|------|-------|-----|--------|
| ex1  | 1.000 | 1.0 | pass   |
| p01  | 0.613 | 0.4 | pass   |
| p02  | 0.469 | 0.4 | pass   |
| p03  | 0.765 | 0.4 | pass   |
| p04  | 0.509 | 0.4 | pass   |
| p05  | 0.637 | 0.4 | pass   |
| p06  | 0.448 | 0.4 | pass   |
| p07  | 0.631 | 0.4 | pass   |
| p08  | 0.801 | 0.4 | pass   |
| p09  | 0.549 | 0.4 | pass   |
| p10  | 1.000 | 0.4 | pass (empty list) |
| p11  | 1.000 | 0.4 | pass (empty list) |
| p12  | 1.000 | 0.4 | pass (empty list) |

Total: **100/100 dev points**. Leave-one-snapshot-out evaluation of the
same pipeline (refitting on 11 snapshots, testing the 12th) also passes
all 12 practice snapshots, total score 8.49/12.
