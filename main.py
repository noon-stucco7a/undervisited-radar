"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of game records per input file and writes, for each,
a ranked shortlist of the games under 25,000 visits most likely to pass
100,000 visits within the 30 days after the snapshot.

Approach
--------
For every eligible game the next 30 days are projected from its last
14 days of daily visits:

* the active window starts at the first non-zero day (the leading zeros
  are the days before release);
* daily counts are winsorized at 3.6x the window median, so a single
  spike day cannot fake a breakout;
* the growth factor is exp(Theil-Sen slope of log(count + 1)) over the
  window -- a median of pairwise slopes, robust to one wild day -- and
  is clipped to [0.926, 1.106] per day;
* the level is the median of the last three days, and the projected
  gain compounds the level at that factor over 30 days.

The projected total (visits + gain) is adjusted by a staying-power
multiplier built from the favorites share and the average session
length, and by a small penalty for games with at most two days of
history, whose slope says nothing yet. Games are ranked by the adjusted
total; only games whose raw projected total clears a bar are listed.

The bar and the list length depend on the kind of week, read off the
platform as a whole: the median per-game ratio of the last three days
to the first three. In a viral week (median ratio >= 1.20) growth runs
hot, so the bar is lower and up to ten games are listed; in a quiet or
normal week the bar is higher and at most five are listed. In a week
where nothing breaks out the platform drifts down and weakens: when
both the platform's second-half/first-half visit ratio is under 1.09
and the median per-game ratio is under 0.86, the answer is the empty
list, the only answer that scores on such a week.

The constants were tuned on the twelve public practice snapshots (three
of each kind of week, outcomes included); see README.md.

The program is deterministic: no randomness, and every ordering is
fully sorted, so two runs write identical bytes.
"""

import json
import math
import os
import statistics
import sys

ELIGIBLE_MAX_VISITS = 25000
BREAKOUT_TOTAL = 100000

# Projection constants (tuned on the practice snapshots).
WINSOR_CAP = 3.6          # daily counts are capped at this x window median
R_MIN = 0.926             # daily growth factor clip, low
R_MAX = 1.106             # daily growth factor clip, high
HORIZON_DAYS = 30

# Staying-power / history adjustments to the ranking score.
W_FAVORITES = 2.936       # exp weight on favorites / visits
W_SESSION = 0.104         # exp weight on (avg_session_min - 15) / 15
W_NEW = -0.357            # exp weight for games with <= 2 active days

# Week-kind thresholds.
VIRAL_MED_RATIO = 1.20    # median per-game ratio at/above -> viral week
BAR_QUIET = 121000.0      # projected-total bar, quiet / normal week
BAR_VIRAL = 77600.0       # projected-total bar, viral week
PICKS_QUIET = 5
PICKS_VIRAL = 10
GATE_DRIFT = 1.09         # no-breakout gate: platform drift under this ...
GATE_MED_RATIO = 0.86     # ... and median per-game ratio under this -> []


def theil_sen_log_slope(values):
    """Median pairwise slope of log(v + 1); 0.0 for fewer than 2 points."""
    logs = [math.log(v + 1.0) for v in values]
    slopes = []
    for i in range(len(logs)):
        for j in range(i + 1, len(logs)):
            slopes.append((logs[j] - logs[i]) / (j - i))
    if not slopes:
        return 0.0
    return statistics.median(slopes)


def projected_total(game):
    """Projected visits 30 days after the snapshot, and the active days."""
    daily = [float(x) for x in game.get("daily_visits", [])]
    first_live = next((i for i, v in enumerate(daily) if v > 0), len(daily))
    active = daily[first_live:]
    if not active or sum(active) <= 0:
        return 0.0, 0
    median = statistics.median(active)
    if median > 0:
        cap = WINSOR_CAP * median
        active = [min(v, cap) for v in active]
    slope = theil_sen_log_slope(active)
    r = math.exp(max(math.log(R_MIN), min(math.log(R_MAX), slope)))
    level = statistics.median(active[-3:])
    if r == 1.0:
        gain = level * HORIZON_DAYS
    else:
        gain = level * r * (r ** HORIZON_DAYS - 1.0) / (r - 1.0)
    return game.get("visits", 0) + gain, len(active)


def platform_stats(games):
    """Whole-snapshot drift and the median per-game last3/first3 ratio."""
    drift = 1.0
    first = second = 0
    for g in games:
        daily = g.get("daily_visits", [])
        if len(daily) >= 4:
            half = len(daily) // 2
            first += sum(daily[:half])
            second += sum(daily[half:])
    if first > 0:
        drift = second / first
    ratios = []
    for g in games:
        daily = g.get("daily_visits", [])
        if len(daily) >= 6:
            head = sum(daily[:3])
            tail = sum(daily[-3:])
            if head >= 30:
                ratios.append(tail / head)
    med_ratio = statistics.median(ratios) if ratios else 1.0
    return drift, med_ratio


def solve(snapshot):
    """Return the ranked shortlist of game ids for one snapshot."""
    games = snapshot.get("games", [])
    drift, med_ratio = platform_stats(games)
    if drift < GATE_DRIFT and med_ratio < GATE_MED_RATIO:
        return []
    if med_ratio >= VIRAL_MED_RATIO:
        bar, max_picks = BAR_VIRAL, PICKS_VIRAL
    else:
        bar, max_picks = BAR_QUIET, PICKS_QUIET
    ranked = []
    for game in games:
        visits = game.get("visits", 0)
        if visits >= ELIGIBLE_MAX_VISITS:
            continue
        total, active_days = projected_total(game)
        if total <= 0:
            continue
        favorites = game.get("favorites", 0) / visits if visits else 0.0
        session = game.get("avg_session_min", 0.0)
        adjust = math.exp(W_FAVORITES * favorites
                          + W_SESSION * (session - 15.0) / 15.0)
        if active_days <= 2:
            adjust *= math.exp(W_NEW)
        ranked.append((total * adjust, total, game.get("id", "")))
    ranked.sort(key=lambda item: (-item[0], item[2]))
    return [gid for _score, total, gid in ranked
            if total >= bar][:max_picks]


def main(argv):
    in_dir = argv[1] if len(argv) > 1 else os.environ.get("INPUT_DIR", "/input")
    out_dir = argv[2] if len(argv) > 2 else os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if not name.endswith(".in"):
            continue
        try:
            with open(os.path.join(in_dir, name), encoding="utf-8") as handle:
                snapshot = json.load(handle)
            picks = solve(snapshot)
        except Exception:
            # A malformed snapshot must not sink the run: an empty list
            # is a valid answer (and the only scoring one on a week
            # where nothing breaks out).
            picks = []
        out_name = name[:-len(".in")] + ".out"
        with open(os.path.join(out_dir, out_name), "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"ranked": picks}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
