"""numbers: every number the entry claims, rerun and checked against the event table.

Run from the repo root: .venv/bin/python -I checks/numbers.py
Reads the committed web/data/model.json and data/events.parquet (written by twofouls/build.py).
Exits 0 only when the goal is met. Prints one line.

What it expects in model.json:
  third_foul: chance of a third foul before halftime for starters who played on (60 seconds or more
    on the floor after the second foul), by foul-rate group (low, middle, high). The rate is fouls
    per 40 minutes in the player's other games that season. Fitted without 2026, tested on 2026.
    {fit_seasons, test_season, min_minutes, cuts: [a, b], baseline_rate,
     test: {n, brier_model, brier_baseline, gap_before, gap_after,
            by_group: [{group, n, predicted, actual}]}}
  labels_2026: the points model run twice on 2026, once per way of telling who played on.
    {rule: {effect, lo, hi, n}, on_floor: {effect, lo, hi, n}, agree}
"""
import json, math, os, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(ROOT)


def stop(expected, saw):
    print(f"FAIL numbers: expected {expected}; saw {saw}")
    sys.exit(1)


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


if not os.path.exists("data/events.parquet"):
    stop("data/events.parquet (run twofouls/build.py)", "no file")
m = json.load(open("web/data/model.json"))

# 1. Third foul chance by foul-rate group, tested on a season left out of the fit.
t = m.get("third_foul")
if not isinstance(t, dict):
    stop("a third_foul block in web/data/model.json: chance by foul-rate group, fitted without 2026, tested on 2026", f"top-level keys {sorted(m)}")
test = t.get("test") or {}
if t.get("test_season") != 2026 or 2026 in (t.get("fit_seasons") or [2026]):
    stop("third_foul fitted without 2026 and tested on 2026", f"fit {t.get('fit_seasons')}, test {t.get('test_season')}")
cuts = t.get("cuts") or []
groups = {g.get("group"): g for g in test.get("by_group") or []}
if len(cuts) != 2 or not all(num(c) for c in cuts) or set(groups) != {"low", "middle", "high"}:
    stop("two cut points and test.by_group for low, middle, high", f"cuts {cuts}, groups {sorted(groups)}")
for k in ("n", "brier_model", "brier_baseline", "gap_before", "gap_after"):
    if not num(test.get(k)):
        stop(f"third_foul.test.{k} as a number", repr(test.get(k)))
if not num(t.get("baseline_rate")) or not num(t.get("min_minutes")):
    stop("third_foul.baseline_rate (one rate for everyone, from the fit seasons) and min_minutes", f"{t.get('baseline_rate')!r}, {t.get('min_minutes')!r}")

import pandas as pd
ev = pd.read_parquet("data/events.parquet")
e = ev[(ev.season == 2026) & ev.clean & (ev.on_secs_rest_of_half >= 60)].copy()
other_min = e.season_minutes - pd.to_numeric(e.minutes, errors="coerce")
e["rate"] = (e.season_fouls - e.final_fouls) / other_min * 40
e = e[(other_min >= t["min_minutes"]) & e.rate.notna()]
e["group"] = pd.cut(e.rate, [-1, cuts[0], cuts[1], 1e9], labels=["low", "middle", "high"]).astype(str)
real = e.groupby("group").third_before_half.agg(["mean", "size"])
for g in ("low", "middle", "high"):
    r, s = real.loc[g], groups[g]
    if int(s.get("n", -1)) != int(r["size"]) or abs(s.get("actual", 9) - r["mean"]) > 0.005:
        stop(f"{g} group in 2026: n {int(r['size'])}, actual {r['mean']:.3f} (from data/events.parquet, rate from other games)", f"n {s.get('n')}, actual {s.get('actual')}")
n = int(real["size"].sum())
before = float(sum(abs(t["baseline_rate"] - real.loc[g, "mean"]) * real.loc[g, "size"] for g in groups) / n)
after = float(sum(abs(groups[g]["predicted"] - real.loc[g, "mean"]) * real.loc[g, "size"] for g in groups) / n)
y = e.third_before_half.astype(float)
brier_base = float(((t["baseline_rate"] - y) ** 2).mean())
brier_model = float(((e.group.map({g: groups[g]["predicted"] for g in groups}).astype(float) - y) ** 2).mean())
for name, mine in (("n", n), ("gap_before", before), ("gap_after", after), ("brier_baseline", brier_base), ("brier_model", brier_model)):
    if abs(test[name] - mine) > 0.002:
        stop(f"third_foul.test.{name} = {mine:.4f} when recounted", test[name])

# 2. The points model on 2026, once with the no-lineup rule and once with real on-floor seconds.
lab = m.get("labels_2026")
if not isinstance(lab, dict):
    stop("a labels_2026 block: the 2026 effect with the rule and with on-floor seconds, side by side", "none")
for k in ("rule", "on_floor"):
    b = lab.get(k) or {}
    if not all(num(b.get(x)) for x in ("effect", "lo", "hi", "n")) or not b["lo"] <= b["effect"] <= b["hi"] or b["n"] < 5000:
        stop(f"labels_2026.{k} with effect inside lo to hi and n of 5000 or more", b)
overlap = lab["rule"]["lo"] <= lab["on_floor"]["hi"] and lab["on_floor"]["lo"] <= lab["rule"]["hi"]
if lab.get("agree") is not overlap:
    stop(f"labels_2026.agree == {overlap} (do the two 90% ranges overlap)", repr(lab.get("agree")))

times = f"{before / after:.1f} times closer" if 0 < after < before else "no closer"
print(f"ok numbers: third foul before halftime, 2026, n={n}: one rate for all misses a group's real rate by {before * 100:.1f} in 100, "
      f"his group's rate by {after * 100:.1f} ({times}); Brier {brier_model:.4f} vs {brier_base:.4f}; "
      f"2026 effect rule {lab['rule']['effect']:.2f} vs on-floor {lab['on_floor']['effect']:.2f}, agree={overlap}")
