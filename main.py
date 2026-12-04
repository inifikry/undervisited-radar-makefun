#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot JSON ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes {"ranked": [game ids]} to /output/<id>.out.

Method (fitted on the 12 public practice snapshots):
  * Per game, a spike-robust recent rate and log-growth slope are estimated
    from its 14 daily counts. A one-day jump of >= 2.5x, or a peak followed
    by a collapse to under 45% of the peak, marks a spike-and-fade game,
    which never broke out in the practice data, so it scores zero.
  * A linear model predicts log10 of the game's visits over the next 30
    days from its rate, slope (shrunk when few nonzero days were seen, so
    a 2-day launch cannot claim a huge slope), favorites share, session
    length, age, and the platform drift of the week. The breakout
    probability is the normal CDF of (predicted log gain - log need) /
    sigma, where need = 100000 - visits.
  * The week itself is classified from the platform drift and the median
    7-day log slope of eligible games: a week with almost no drift and no
    median growth is a no-breakout week and gets an empty list; quiet
    weeks list at most 3, normal at most 6, viral weeks list 10. The list
    length follows the expected number of breakouts, because the score's
    denominator grows with the list length.

Pure standard library, deterministic, no network, no randomness.
"""

import json
import math
import os
import sys

# Linear model for log10(future 30-day visits + 1), fitted by least squares
# on the 12 public practice snapshots (2008 eligible non-spike games).
# Features: [1, log10(rate+1), g, g*30, log10(days), fav, sess/10, drift,
#            is_new, is_new*log10(rate+1), log10(visits+1)]
# where g is the daily log-growth slope, clipped to [-0.15, 0.25] and shrunk
# by min(1, nnz/5) for games with few nonzero days.
WEIGHTS = [1.08374, 1.106319, 0.003142, 0.094246, 0.061278, 0.850279,
           0.042143, 0.152617, 0.561466, -0.232401, -0.062295]
SIGMA = 0.30          # residual std of the log-gain model
SHRINK_K = 5.0        # slope shrinkage divisor (nonzero-day count)
JUMP_MAX = 2.5        # one-day jump at/above this is a spike, never a breakout
DECAY_MAX = 0.45      # post-peak mean below this fraction of the peak is a fade
PMIN = 0.05           # minimum breakout probability to be listed
CAPS = {"quiet": 3, "normal": 6, "viral": 10}
MULT = {"quiet": 1.0, "normal": 1.3, "viral": 2.0}


def series_stats(d):
    """Spike-robust rate, log-growth slope and spike flags for one game."""
    n = len(d)
    max_jump = 0.0
    for i in range(n - 1):
        if d[i] > 0 and d[i + 1] > 0:
            r = d[i + 1] / d[i]
            if r > max_jump:
                max_jump = r
    spike_days = set()
    for i in range(1, n):
        if d[i - 1] > 0 and d[i] > 0 and d[i] / d[i - 1] >= JUMP_MAX:
            spike_days.add(i)
    mx = max(d) if d else 0
    peak_idx = d.index(mx) if mx > 0 else -1
    decay = 1.0
    if peak_idx >= 0 and peak_idx <= n - 3:
        post = sum(d[peak_idx + 1:]) / len(d[peak_idx + 1:])
        decay = post / mx if mx > 0 else 1.0
    pts = [(i, x) for i, x in enumerate(d) if x > 0 and i not in spike_days]
    if len(pts) >= 2:
        use = pts[-10:]
        m = len(use)
        # weighted log-linear fit, weights rising linearly 0.5 -> 1.0
        sw = sx = sy = sxx = sxy = 0.0
        for k, (i, x) in enumerate(use):
            w = 0.5 + 0.5 * (k / (m - 1)) if m > 1 else 1.0
            y = math.log(x)
            sw += w
            sx += w * i
            sy += w * y
            sxx += w * i * i
            sxy += w * i * y
        den = sw * sxx - sx * sx
        slope = (sw * sxy - sx * sy) / den if den else 0.0
    else:
        slope = 0.0
    last = [x for _, x in pts[-3:]]
    rate = sum(last) / len(last) if last else 0.0
    return {"rate": rate, "slope": slope, "max_jump": max_jump,
            "decay": decay, "peak_idx": peak_idx, "nnz": len(pts)}


def is_spike(st, n):
    if st["max_jump"] >= JUMP_MAX:
        return True
    if st["peak_idx"] >= 0 and st["peak_idx"] <= n - 3 and st["decay"] < DECAY_MAX:
        return True
    return False


def log_slope_7(d):
    """Plain 7-day log slope (used only for the week classification)."""
    w = min(7, len(d))
    seg = d[-w:]
    ys = [math.log(x + 1) for x in seg]
    mx = (w - 1) / 2.0
    my = sum(ys) / w
    num = sum((i - mx) * (y - my) for i, y in enumerate(ys))
    den = sum((i - mx) ** 2 for i in range(w))
    return num / den if den else 0.0


def week_stats(games):
    """Platform drift and median eligible 7-day slope for the snapshot."""
    n = len(games[0]["daily_visits"]) if games else 0
    if n == 0:
        return 1.0, 0.0
    half = max(1, n // 2)
    tot = [sum(g["daily_visits"][t] for g in games) for t in range(n)]
    first = sum(tot[:half]) / half
    last = sum(tot[n - half:]) / half
    drift = last / first if first > 0 else 1.0
    slopes = sorted(log_slope_7(g["daily_visits"])
                    for g in games if g["visits"] < 25000)
    med = slopes[len(slopes) // 2] if slopes else 0.0
    return drift, med


def design(rate, slope, nnz, days, fav, sess, drift, visits):
    g = slope
    if g > 0.25:
        g = 0.25
    elif g < -0.15:
        g = -0.15
    g = g * min(1.0, nnz / SHRINK_K)
    lr = math.log10(rate + 1)
    is_new = 1.0 if days <= 4 else 0.0
    return [1.0, lr, g, g * 30, math.log10(max(days, 1)), fav, sess / 10.0,
            drift, is_new, is_new * lr, math.log10(visits + 1)]


def norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def solve(snapshot):
    games = snapshot.get("games", [])
    if not games:
        return []
    drift, med_slope = week_stats(games)
    scored = []
    for g in games:
        visits = g["visits"]
        if visits >= 25000:
            continue
        d = g["daily_visits"]
        st = series_stats(d)
        if st["rate"] <= 0 or is_spike(st, len(d)):
            scored.append((0.0, g["id"]))
            continue
        fav = g["favorites"] / visits if visits > 0 else 0.0
        feats = design(st["rate"], st["slope"], st["nnz"],
                       g["days_since_release"], fav,
                       g["avg_session_min"], drift, visits)
        pred = sum(w * f for w, f in zip(WEIGHTS, feats))
        need = 100000 - visits
        p = norm_cdf((pred - math.log10(need)) / SIGMA)
        scored.append((p, g["id"]))
    scored.sort(key=lambda t: (-t[0], t[1]))
    exp_count = sum(p for p, _ in scored)
    if med_slope < 0.005 and drift < 1.08:
        wclass = "none"
    elif med_slope < 0.015:
        wclass = "quiet"
    elif med_slope < 0.042:
        wclass = "normal"
    else:
        wclass = "viral"
    if wclass == "none":
        return []
    k = int(round(exp_count * MULT[wclass]))
    k = max(0, min(CAPS[wclass], k))
    return [gid for p, gid in scored[:k] if p >= PMIN]


def main(argv):
    if len(argv) >= 3:
        in_path, out_path = argv[1], argv[2]
    else:
        in_dir = "/input"
        out_dir = "/output"
        cands = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
        if not cands:
            sys.stderr.write("no .in file in /input\n")
            return 1
        name = cands[0]
        in_path = os.path.join(in_dir, name)
        out_path = os.path.join(out_dir, name[:-3] + ".out")
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    ranked = solve(snapshot)
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": ranked}))
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
