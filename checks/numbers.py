"""numbers: every number the entry claims, rerun and checked against the event table.

Run from the repo root: .venv/bin/python -I checks/numbers.py
Reads the committed web/data/model.json and data/events.parquet (written by twofouls/build.py).
Exits 0 only when the goal is met. Prints one line.

What it expects in model.json:
  third_foul: chance of a third foul before halftime by foul-rate group (low, middle, high) and by
    more minutes on the floor. One rate per group, fitted without 2026. Tested on 2026 against the
    real share by minutes on the floor, recounted here one starter at a time.
    {fit_seasons, test_season, min_minutes, minutes, fit: {cuts, per_40, by_group: [{group, per_40}]},
     test: {n, gap_group, gap_one_rate, by_group: [{group, n, points: [{minutes, fitted, actual, still_on}]}]}}
  sat: 2026 starters with a minute or more left who never came back before halftime, and how many
    had under a 10 and a 20 in 100 chance even playing every second left.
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

# 1. Third foul chance by foul-rate group and minutes on the floor, tested on a season left out of the fit.
t = m.get("third_foul")
if not isinstance(t, dict):
    stop("a third_foul block in web/data/model.json, fitted without 2026 and tested on 2026", f"top-level keys {sorted(m)}")
if t.get("test_season") != 2026 or 2026 in (t.get("fit_seasons") or [2026]):
    stop("third_foul fitted without 2026 and tested on 2026", f"fit {t.get('fit_seasons')}, test {t.get('test_season')}")
cuts, mins = t["fit"]["cuts"], t["minutes"]
if len(cuts) != 2 or not all(num(c) for c in cuts) or len(mins) < 3:
    stop("two cut points and three or more minute choices", f"cuts {cuts}, minutes {mins}")

import pandas as pd
ev = pd.read_parquet("data/events.parquet")
e = ev[ev.clean].copy()
other_min = e.season_minutes - pd.to_numeric(e.minutes, errors="coerce")
e["rate"] = (e.season_fouls - e.final_fouls) / other_min * 40
e = e[(other_min >= t["min_minutes"]) & e.rate.notna()]
e["group"] = ["low" if r <= cuts[0] else "middle" if r <= cuts[1] else "high" for r in e.rate]
on = e[e.on_secs_rest_of_half > 0]
fit, test = on[on.season.isin(t["fit_seasons"])], on[on.season == 2026]


def per_40(r):
    return 2400 * int(r.third_before_half.sum()) / float(r.at_risk_secs.sum())


def real_share(r, minutes):
    """Walk up the clock second by second: at each third foul, the share of those still on who got one."""
    left, by_sec = 1.0, {}
    for s, y in zip(r.at_risk_secs, r.third_before_half):
        a = by_sec.setdefault(float(s), [0, 0]); a[0] += 1; a[1] += bool(y)
    still = len(r)
    for s in sorted(by_sec):
        if s > minutes * 60:
            break
        n, y = by_sec[s]; left *= 1 - y / still; still -= n
    return 1 - left


own = one = 0.0
everyone = per_40(fit)
if abs(everyone - t["fit"]["per_40"]) > 0.005:
    stop(f"one rate for everyone of {everyone:.3f} per 40 minutes on the floor", t["fit"]["per_40"])
for f, g in zip(t["fit"]["by_group"], t["test"]["by_group"]):
    k, r = f["group"], test[test.group == f["group"]]
    rate = per_40(fit[fit.group == k])
    if g["group"] != k or g["n"] != len(r) or abs(rate - f["per_40"]) > 0.005:
        stop(f"{k}: {len(r)} starters in 2026, fitted {rate:.3f} per 40", f"{g['group']}, {g['n']}, {f['per_40']}")
    last = 0
    for p in g["points"]:
        want, real = 1 - math.exp(-rate * p["minutes"] / 40), real_share(r, p["minutes"])
        if abs(p["fitted"] - want) > 0.002 or abs(p["actual"] - real) > 0.002:
            stop(f"{k}, {p['minutes']} minutes: fitted {want:.3f}, real {real:.3f}", f"{p['fitted']:.3f}, {p['actual']:.3f}")
        if p["fitted"] <= last:
            stop(f"{k}: a higher chance for more minutes", g["points"])
        last = p["fitted"]
        own += len(r) * abs(want - real) / len(mins)
        one += len(r) * abs(1 - math.exp(-everyone * p["minutes"] / 40) - real) / len(mins)
own, one = own / len(test), one / len(test)
for name, mine in (("gap_group", own), ("gap_one_rate", one)):
    if abs(t["test"][name] - mine) > 0.002:
        stop(f"third_foul.test.{name} = {mine:.4f} when recounted", t["test"][name])
if not own < one:
    stop("the group rates to beat one rate for everyone on 2026", f"{own:.4f} against {one:.4f}")

sat = e[(e.season == 2026) & (e.on_secs_rest_of_half == 0) & (e.secs_left_in_half >= 60)]
rates = {f["group"]: f["per_40"] for f in t["fit"]["by_group"]}
full = [1 - math.exp(-rates[g] * s / 2400) for g, s in zip(sat.group, sat.secs_left_in_half)]
low10, low20 = sum(c < 0.10 for c in full), sum(c < 0.20 for c in full)
sl = m["sat"]
if (sl["sat"], sl["under_10"], sl["under_20"]) != (len(sat), low10, low20):
    stop(f"{low10} and {low20} of {len(sat)} starters who never came back under 10 and 20 in 100", sl)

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

print(f"ok numbers: third foul by minutes on the floor, 2026, n={len(test)}: his group's rate misses the real share by {own * 100:.1f} in 100, one rate for all by {one * 100:.1f}; "
      f"{low20} of {len(sat)} who never came back were under 20% for all the time left; "
      f"2026 effect rule {lab['rule']['effect']:.2f} vs on-floor {lab['on_floor']['effect']:.2f}, agree={overlap}")
