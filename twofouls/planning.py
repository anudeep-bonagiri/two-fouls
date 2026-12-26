"""The planning number: how many more minutes a two-foul starter can play at the
risk the coach picks.

The fitted third foul rates (web/data/model.json) read low in 2025-26. This
raises them by one share, learned on 2025-26 only, and scores the raised rates
once on 2026-27. The plan and the pass mark are in docs/PLANNING_TEST.md.

Usage, from the repo root:
  python -I twofouls/planning.py learn   writes web/data/planning.json
  python -I twofouls/planning.py test    adds the 2026-27 score, once
"""
import hashlib, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
from twofouls import core

RAW, MODEL, OUT = "data/raw", "web/data/model.json", "web/data/planning.json"
MIN_OTHER_MINUTES = 100
RISKS = [0.10, 0.15, 0.20, 0.25, 0.30]  # chance of a third foul a coach can pick
OPENS_ON = 0.20
LEARN = (2026, "2025-12-23")  # season, last day. The same part of the season as the test
TEST = (2027, "2026-12-23")
BANDS = [("more than 10 minutes", 600, 1201), ("5 to 10 minutes", 300, 600), ("1 to 5 minutes", 60, 300)]
MARK = {"gap": 0.02, "over_at_20": 0.02}


def season_events(raw, season, through=None):
    """Second foul events of one season with on-floor seconds and each player's
    season minutes and fouls. through cuts the season at a day, so a player's
    foul rate uses only what was known by then."""
    pbp, box = core.load_season(raw, season)
    if through:
        day = pd.read_parquet(f"{raw}/player_box_{season}.parquet", columns=["game_id", "game_date"]).drop_duplicates("game_id")
        keep = set(day.game_id[pd.to_datetime(day.game_date) <= through])
        pbp, box = pbp[pbp.game_id.isin(keep)], box[box.game_id.isin(keep)]
    ev = core.add_on_floor(core.second_foul_events(pbp, box), pbp)
    b = box.assign(minutes=pd.to_numeric(box.minutes, errors="coerce"), fouls=pd.to_numeric(box.fouls, errors="coerce"))
    tot = b.groupby("athlete_id")[["minutes", "fouls"]].sum().rename(columns={"minutes": "season_minutes", "fouls": "season_fouls"})
    tot["season_games"] = b[b.minutes > 0].groupby("athlete_id").size()
    return ev.join(tot, on="athlete_id")


def by_group(rows, cuts):
    """Minutes on the floor and third fouls for each foul-rate group, in the order of core.GROUPS."""
    g = core.rate_group(rows.rate, cuts).to_numpy()
    t, y = (rows.at_risk_secs / 60).to_numpy(float), rows.third_before_half.to_numpy(bool)
    return [(t[g == k], y[g == k]) for k in core.GROUPS]


def real_table(groups, minutes):
    """Kaplan-Meier share with a third foul: one row per group. minutes is one list for all groups or one list each."""
    each = minutes if np.ndim(minutes) == 2 else [minutes] * len(groups)
    return [core.kaplan_meier(t, y, m) for (t, y), m in zip(groups, each)]


def average_gap(groups, real, rates):
    """Real share minus the share the rates give, averaged over the minutes the
    page shows and over groups by size. Above zero means the rates read low."""
    d = [np.mean([p[0] - float(core.chance_by(r, m)) for p, m in zip(row, core.MINUTES)]) for row, r in zip(real, rates)]
    return float(np.average(d, weights=[len(t) for t, _ in groups]))


def average_miss(groups, real, rates):
    d = [np.mean([abs(p[0] - float(core.chance_by(r, m))) for p, m in zip(row, core.MINUTES)]) for row, r in zip(real, rates)]
    return float(np.average(d, weights=[len(t) for t, _ in groups]))


def learn_raise(groups, rates):
    """The one share every rate is multiplied by so the average gap is zero."""
    real, lo, hi = real_table(groups, core.MINUTES), 0.5, 2.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if average_gap(groups, real, [r * mid for r in rates]) > 0 else (lo, mid)
    return (lo + hi) / 2


def score(groups, fitted, planned):
    """Both sets of rates against the real shares, and the check a coach needs:
    give each group the minutes the plan allows at a risk, and count how many
    really had a third foul by then."""
    real = real_table(groups, core.MINUTES)
    size = [len(t) for t, _ in groups]
    budgets = [[core.minutes_to(r, x) for x in RISKS] for r in planned]
    by_then = real_table(groups, budgets)
    points = lambda rates: sum(p[0] > float(core.chance_by(r, m)) for row, r in zip(real, rates) for p, m in zip(row, core.MINUTES))
    return {
        "n": int(sum(size)), "thirds": int(sum(y.sum() for _, y in groups)), "points": len(core.GROUPS) * len(core.MINUTES),
        "gap_fitted": average_gap(groups, real, fitted), "gap_planned": average_gap(groups, real, planned),
        "miss_fitted": average_miss(groups, real, fitted), "miss_planned": average_miss(groups, real, planned),
        "real_above_fitted": int(points(fitted)), "real_above_planned": int(points(planned)),
        "risk_check": [{"risk": x, "real": float(np.average([row[i][0] for row in by_then], weights=size)),
                        "by_group": [{"minutes": budgets[g][i], "real": row[i][0], "lo": row[i][1], "hi": row[i][2], "still_on": row[i][3]} for g, row in enumerate(by_then)]}
                       for i, x in enumerate(RISKS)],
        "by_group": [{"group": k, "n": n, "points": [{"minutes": m, "actual": p[0], "actual_lo": p[1], "actual_hi": p[2], "still_on": p[3]} for m, p in zip(core.MINUTES, row)]}
                     for k, n, row in zip(core.GROUPS, size, real)],
    }


def verdict(s):
    """The three marks from docs/PLANNING_TEST.md. All three must hold."""
    at_20 = next(r["real"] for r in s["risk_check"] if r["risk"] == OPENS_ON)
    marks = {"gap": abs(s["gap_planned"]) <= MARK["gap"], "closer": s["miss_planned"] < s["miss_fitted"], "at_20": at_20 <= OPENS_ON + MARK["over_at_20"]}
    return {**{k: bool(v) for k, v in marks.items()}, "passed": bool(all(marks.values()))}


def sitting(rows):
    """What happened to two-foul starters who sat to halftime next to those who
    came back in, by the time left at the second foul. Minutes are the game's
    minutes minus his average in his other games. A count, not a cause: coaches
    chose who sat."""
    r = rows[rows.secs_left_in_half >= 60].copy()
    played = pd.to_numeric(r.minutes, errors="coerce")
    r["short"] = played - (r.season_minutes - played) / (r.season_games - 1).clip(lower=1)
    r["out"] = r.final_fouls >= 5
    out = []
    for label, lo, hi in BANDS:
        b = r[(r.secs_left_in_half >= lo) & (r.secs_left_in_half < hi)]
        sat, back = b[b.on_secs_rest_of_half == 0], b[b.on_secs_rest_of_half > 0]
        if len(sat) < 2 or len(back) < 2:
            continue
        less = back.short.mean() - sat.short.mean()
        se = float(np.sqrt(sat.short.var() / len(sat) + back.short.var() / len(back)))
        p, q = sat.out.mean(), back.out.mean()
        so = float(np.sqrt(p * (1 - p) / len(sat) + q * (1 - q) / len(back)))
        out.append({"label": label, "min_secs": lo, "max_secs": hi, "sat": int(len(sat)), "came_back": int(len(back)),
                    "minutes_less": float(less), "minutes_less_lo": float(less - 1.645 * se), "minutes_less_hi": float(less + 1.645 * se),
                    "fouled_out_sat": float(p), "fouled_out_came_back": float(q), "fouled_out_less": float(q - p), "fouled_out_less_lo": float(q - p - 1.645 * so), "fouled_out_less_hi": float(q - p + 1.645 * so)})
    return out


def prize(rows, cuts, planned):
    """Starters with a minute or more left who never came back before halftime.
    For each risk: how many could have played every second left and stayed under
    it, and the minutes each could have had, both by the planning rates."""
    sat = rows[(rows.on_secs_rest_of_half == 0) & (rows.secs_left_in_half >= 60)]
    rate = core.rate_group(sat.rate, cuts).map(dict(zip(core.GROUPS, planned))).to_numpy(float)
    left = sat.secs_left_in_half.to_numpy(float) / 60
    chance = core.chance_by(rate, left)
    return {"sat": int(len(sat)), "minutes_left": float(left.mean()), "by_risk": [
        {"risk": x, "whole_half": int((chance < x).sum()), "minutes_each": float(np.minimum(left, -np.log(1 - x) / rate * 40).mean())} for x in RISKS]}


def learn():
    tf = json.load(open(MODEL))["third_foul"]
    cuts, fitted = tf["fit"]["cuts"], [g["per_40"] for g in tf["fit"]["by_group"]]
    groups = by_group(core.stayed_on(core.with_rate(season_events(RAW, *LEARN), MIN_OTHER_MINUTES)), cuts)
    k = learn_raise(groups, fitted)
    planned = [r * k for r in fitted]
    whole = core.with_rate(season_events(RAW, LEARN[0]), MIN_OTHER_MINUTES)
    return {"raise": k, "risks": RISKS, "opens_on": OPENS_ON, "learn_season": LEARN[0], "learn_through": LEARN[1], "learned_on": score(groups, fitted, planned),
            "by_group": [{"group": g, "per_40": r, "chance": [float(core.chance_by(r, m)) for m in core.MINUTES], "minutes_to_1_in_5": core.minutes_to(r, 0.2)} for g, r in zip(core.GROUPS, planned)],
            "sitting": {"season": LEARN[0], "bands": sitting(whole)}, "prize": {"season": LEARN[0], **prize(whole, cuts, planned)}}


def test(out):
    tf = json.load(open(MODEL))["third_foul"]
    cuts, fitted = tf["fit"]["cuts"], [g["per_40"] for g in tf["fit"]["by_group"]]
    ev = season_events(RAW, *TEST)
    s = score(by_group(core.stayed_on(core.with_rate(ev, MIN_OTHER_MINUTES)), cuts), fitted, [g["per_40"] for g in out["by_group"]])
    return {"season": TEST[0], "through": TEST[1], "games": int(ev.game_id.nunique()),
            "play_by_play_sha256": hashlib.sha256(open(f"{RAW}/play_by_play_{TEST[0]}.parquet", "rb").read()).hexdigest(), **s, "marks": verdict(s)}


def report(s, name):
    c = lambda v: f"{v * 100:+.1f}"
    print(f"{name}: {s['n']} starters, {s['thirds']} third fouls.")
    print(f"  Real minus fitted {c(s['gap_fitted'])} in 100, real above at {s['real_above_fitted']} of {s['points']} points, average miss {s['miss_fitted'] * 100:.1f}.")
    print(f"  Real minus planned {c(s['gap_planned'])} in 100, real above at {s['real_above_planned']} of {s['points']} points, average miss {s['miss_planned'] * 100:.1f}.")
    for r in s["risk_check"]:
        print(f"  Risk picked {r['risk'] * 100:.0f} in 100: really {r['real'] * 100:.1f}. " + ", ".join(f"{g} {x['minutes']:.1f} min {x['real'] * 100:.1f}" for g, x in zip(core.GROUPS, r["by_group"])))


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    if sys.argv[1:] == ["learn"]:
        old = json.load(open(OUT)) if os.path.exists(OUT) else {}
        out = {**learn(), **({"test": old["test"]} if "test" in old else {})}
        print(f"Raise every fitted rate by {out['raise'] * 100 - 100:.1f}%.")
        report(out["learned_on"], f"Learned on {LEARN[0]} through {LEARN[1]}")
        for g in out["by_group"]:
            print(f"  {g['group']}: {g['per_40']:.2f} per 40, 1 in 5 after {g['minutes_to_1_in_5']:.1f} minutes")
        for b in out["sitting"]["bands"]:
            print(f"  {b['label']} left: {b['sat']} sat, {b['came_back']} came back. Sitting: {b['minutes_less']:.1f} fewer minutes ({b['minutes_less_lo']:.1f} to {b['minutes_less_hi']:.1f}). Fouled out {b['fouled_out_sat'] * 100:.1f} against {b['fouled_out_came_back'] * 100:.1f} in 100.")
        for r in out["prize"]["by_risk"]:
            print(f"  At {r['risk'] * 100:.0f} in 100: {r['whole_half']} of {out['prize']['sat']} could have played every second left, {r['minutes_each']:.1f} minutes each on average.")
    elif sys.argv[1:] == ["test"]:
        out = json.load(open(OUT))
        if "test" in out:
            sys.exit("The test has been run. It is run once.")
        out["test"] = test(out)
        report(out["test"], f"Tested on {TEST[0]} through {TEST[1]}")
        print("  Marks:", out["test"]["marks"])
    else:
        sys.exit(__doc__)
    json.dump(out, open(OUT, "w"))
