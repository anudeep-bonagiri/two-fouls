"""Build every number the site shows, from the raw season files.

Usage: python -I twofouls/build.py <raw_dir> <out_json> [seasons...]
The last season given is held out for the backtest.
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
from twofouls import core, roster

BUCKETS = [("more than 10 minutes left in the half", 600, 1201), ("5 to 10 minutes left", 300, 600), ("under 5 minutes left", 0, 300)]
CARD = {"season": 2024, "game_id": 401600335, "name": "Mgbako"}


def pct(a, q):
    return float(np.percentile(a, q))


KEEP = 300  # coefficient draws saved per clock band for the page's sit and play ranges


def fit(G, counts):
    """IV effect with a 90% range, the naive effect, and coefficient draws.
    G holds the per team-season sums from core.cluster_moments, counts the
    resamples from core.resample_counts."""
    total = G.sum(0)
    beta = core.iv_from_moments(total)
    boot = core.resampled(G, counts)
    draws = core.iv_from_moments(boot)
    nd = core.naive_from_moments(boot)[:, 0]
    k = total.shape[0]
    zx = [2] + list(range(3, k))
    first = float(np.linalg.solve(total[np.ix_(zx, zx)], total[zx, 1])[0])
    lo, hi = pct(draws[:, 0], 5), pct(draws[:, 0], 95)
    return {
        "n": int(round(total[3, 3])), "team_seasons": int((G[:, 3, 3] > 0).sum()),
        "effect": float(beta[0]), "lo": lo, "hi": hi, "proven": core.clears_zero(lo, hi),
        "naive": float(core.naive_from_moments(total)[0]), "naive_lo": pct(nd, 5), "naive_hi": pct(nd, 95),
        "first_stage": first, "share_played": float(total[1, 3] / total[3, 3]),
        "coef": [float(v) for v in beta], "resamples": int(len(counts)),
        "effect_draws": draws[:, 0],
        "draws": [[round(float(v), 4) for v in row] for row in draws[:KEEP]],
    }


def bucket_models(ev, reps):
    """All bands together, each clock band, and the change from the early band
    to the late band. Every fit uses the same resampled team-seasons, so the
    band difference is taken draw by draw."""
    y, d, z, X, cl = core.design(ev)
    left = X[:, 3] * core.HALF
    codes, G = core.cluster_moments(y, d, z, X, cl)
    counts = core.resample_counts(len(codes), reps)
    out = {"all": fit(G, counts)}
    out["all"].pop("draws")
    out["all"].pop("effect_draws")
    out["buckets"] = []
    eff = {}
    for label, lo, hi in BUCKETS:
        m = (left >= lo) & (left < hi)
        f = fit(core.cluster_moments(y[m], d[m], z[m], X[m], cl[m], codes)[1], counts)
        eff[(lo, hi)] = (f["effect"], f.pop("effect_draws"))
        f.update(label=label, min_secs=lo, max_secs=hi)
        out["buckets"].append(f)
    (e, ed), (l, ld) = eff[(600, 1201)], eff[(0, 300)]
    out["shrink"] = {"early": e, "late": l, "change": l - e, **core.band_difference(ed, ld)}
    return out


MIN_OTHER_MINUTES = 100  # minutes in his other games before a player gets a foul rate


def third_foul_block(ev, holdout):
    """Chance of a third foul before halftime for starters who played on, by
    foul-rate group. Cuts and group rates come from the seasons before the
    holdout that have substitution rows. The holdout is only scored."""
    rows = core.played_on_with_rate(ev, MIN_OTHER_MINUTES)
    fit_rows = rows[rows.season != holdout]
    fitted = core.third_foul_fit(fit_rows)
    return {
        "fit_seasons": sorted(int(s) for s in fit_rows.season.unique()), "test_season": int(holdout),
        "min_minutes": MIN_OTHER_MINUTES, "played_on_secs": core.PLAYED_ON_SECS,
        "cuts": fitted["cuts"], "baseline_rate": fitted["baseline_rate"],
        "fit": {"n": fitted["n"], "games_with_subs": int(ev[ev.has_subs & (ev.season != holdout)].game_id.nunique()), "by_group": fitted["by_group"]},
        "test": core.third_foul_test(fitted, rows[rows.season == holdout]),
    }


def third_foul_clock_block(ev, holdout, cuts):
    """The number the page shows beside a player: chance of a third foul before
    halftime by foul-rate group and clock band of the second foul. Counts every
    starter who was on the floor at all after the second foul. The third_foul
    block needs 60 seconds. Same cuts as that block. The holdout is only scored."""
    rows = core.played_on_with_rate(ev, MIN_OTHER_MINUTES, min_secs=1)
    fit_rows, test_rows = rows[rows.season != holdout], rows[rows.season == holdout]
    fitted = core.third_foul_clock_fit(fit_rows, cuts)
    short = lambda r: int((r.on_secs_rest_of_half < core.PLAYED_ON_SECS).sum())
    return {
        "fit_seasons": sorted(int(s) for s in fit_rows.season.unique()), "test_season": int(holdout),
        "min_minutes": MIN_OTHER_MINUTES, "cuts": fitted["cuts"], "baseline_rate": fitted["baseline_rate"],
        "bands": [{"band": k, "label": label, "min_secs": lo, "max_secs": hi - 1} for k, label, lo, hi in core.CLOCK_BANDS],
        "fit": {"n": fitted["n"], "short_stays": short(fit_rows), "coef": fitted["coef"], "by_group": fitted["by_group"], "cells": fitted["cells"]},
        "test": {**core.third_foul_clock_test(fitted, test_rows), "short_stays": short(test_rows)},
    }


LOW_RISK = 0.10  # a cell counts as low risk when its real test season rate is under this


def sat_low_risk_block(ev, holdout, clock):
    """A count, not a result: test season starters with a foul rate who sat
    (under PLAYED_ON_SECS on the floor between the second foul and halftime)
    in a group and clock cell whose real rate that season, among starters who
    were on the floor, was under LOW_RISK. It does not say what playing them
    would have done."""
    rows = core.played_on_with_rate(ev[ev.season == holdout], MIN_OTHER_MINUTES, min_secs=0)
    sat = rows[rows.on_secs_rest_of_half < core.PLAYED_ON_SECS]
    g, b = core.rate_group(sat.rate, clock["cuts"]), core.clock_band(sat.secs_left_in_half)
    label = {x["band"]: x["label"] for x in clock["bands"]}
    cells = [{"group": c["group"], "band": c["band"], "label": label[c["band"]], "actual": c["actual"],
              "sat": int(((g == c["group"]) & (b == c["band"])).sum())}
             for c in clock["test"]["cells"] if c["actual"] < LOW_RISK]
    return {"season": int(holdout), "under": LOW_RISK, "played_on_secs": core.PLAYED_ON_SECS,
            "sat_with_rate": int(len(sat)), "sat_low_risk": sum(c["sat"] for c in cells), "cells": cells}


def labels_block(ev, season, reps):
    """The points model on one season, twice, on the same second fouls: who
    played on told by the no-lineup rule (named in a play before halftime), and
    by real on-floor seconds (60 or more). Coach habit is rebuilt from each
    label. Both fits use the same resampled team-seasons, so the difference
    has its own range."""
    e = ev[(ev.season == season) & ev.clean].copy()
    e["played_floor"] = e.on_secs_rest_of_half >= core.PLAYED_ON_SECS
    e = core.add_habit(e, played="played_proxy", out="habit_rule")
    e = core.add_habit(e, played="played_floor", out="habit_floor")
    e = e.dropna(subset=["habit_rule", "habit_floor"] + core.USABLE[1:])
    out, draws, codes, counts = {}, {}, None, None
    for key, played, habit in (("rule", "played_proxy", "habit_rule"), ("on_floor", "played_floor", "habit_floor")):
        y, d, z, X, cl = core.design(e, played, habit)
        codes, G = core.cluster_moments(y, d, z, X, cl, codes)
        if counts is None:
            counts = core.resample_counts(len(codes), reps)
        f = fit(G, counts)
        draws[key] = f["effect_draws"]
        out[key] = {k: f[k] for k in ("effect", "lo", "hi", "n", "team_seasons", "share_played", "first_stage", "proven")}
    diff = draws["on_floor"] - draws["rule"]
    r, o = out["rule"], out["on_floor"]
    out["difference"] = {"effect": o["effect"] - r["effect"], "lo": pct(diff, 5), "hi": pct(diff, 95)}
    out["difference"]["proven"] = core.clears_zero(out["difference"]["lo"], out["difference"]["hi"])
    out["agree"] = bool(r["lo"] <= o["hi"] and o["lo"] <= r["hi"])
    sat_rule = e[~e.played_proxy]
    out.update(season=int(season), resamples=int(reps),
               rule_sat=int(len(sat_rule)), rule_sat_but_played_on=int(sat_rule.played_floor.sum()),
               rule_sat_but_on_floor_at_all=int((sat_rule.on_secs_rest_of_half > 0).sum()),
               rule_played=int(e.played_proxy.sum()), rule_played_but_sat=int((e.played_proxy & ~e.played_floor).sum()))
    return out


def shrinks(early, late):
    """The first rule, kept because checks/core.py still reads model.priced by
    it. It passes whenever the under 5 minute range includes zero, which is
    true of any noisy band, so nothing on the page or in the printed answer
    uses it. The answer comes from model.shrink (core.band_difference)."""
    return bool((late["lo"] <= 0 <= late["hi"]) or abs(late["effect"]) < 0.5 * abs(early["effect"]))


def main():
    raw, out_path = sys.argv[1], sys.argv[2]
    seasons = [int(s) for s in sys.argv[3:]] or [2015, 2016, 2017, 2018, 2019, 2020, 2022, 2023, 2024, 2025, 2026]
    reps = int(os.environ.get("TWOFOULS_REPS", "4000"))
    holdout = seasons[-1]
    parts, rates, games = [], [], {}
    for s in seasons:
        pbp, box = core.load_season(raw, s)
        games[s] = int(pbp.game_id.nunique())
        ev = core.add_on_floor(core.second_foul_events(pbp, box), pbp)
        ev = ev.merge(core.team_strength(box), on=["game_id", "team_id"], how="left")
        ev["season"] = s
        mins = pd.to_numeric(box.minutes, errors="coerce")
        r = box.assign(minutes=mins, fouls=pd.to_numeric(box.fouls, errors="coerce")).groupby("athlete_id")[["minutes", "fouls"]].sum()
        ev = ev.join(r.rename(columns={"minutes": "season_minutes", "fouls": "season_fouls"}), on="athlete_id")
        parts.append(ev)
        print(f"{s}: {games[s]} games, {len(ev)} two-foul starters", flush=True)
    ev = core.add_habit(pd.concat(parts, ignore_index=True))
    os.makedirs("data", exist_ok=True)
    ev.drop(columns=["intervals"]).to_parquet("data/events.parquet")

    # On-floor facts, from seasons with substitution rows.
    subs = ev[ev.has_subs]
    clean = subs[subs.clean]
    chart = core.floor_share_by_minute(clean)
    played = clean[clean.on_secs_rest_of_half > 0]
    played60 = clean[clean.on_secs_rest_of_half >= 60]
    two_rate = played.third_before_half.sum() / played.on_secs_rest_of_half.sum() * core.GAME
    normal_rate = played.season_fouls.sum() / played.season_minutes.sum() * 40
    third = []
    for label, lo, hi in BUCKETS:
        b = played60[(played60.secs_left_in_half >= lo) & (played60.secs_left_in_half < hi)]
        third.append({"label": label, "n": int(len(b)), "third_before_half": float(b.third_before_half.mean())})
    on_floor = {
        "seasons": sorted(int(s) for s in subs.season.unique()),
        "games_with_subs": {str(int(s)): int(subs[subs.season == s].game_id.nunique()) for s in subs.season.unique()},
        "starters": int(len(subs)), "clean": int(len(clean)), "dropped_unclean": int(len(subs) - len(clean)),
        "share_of_rest_of_first_half_played": float(clean.on_secs_rest_of_half.sum() / clean.secs_left_in_half.sum()),
        "share_of_second_half_played": float(clean.on_secs_second_half.sum() / (core.HALF * len(clean))),
        "never_returned_before_half": float((clean.on_secs_rest_of_half < 60).mean()),
        "fouls_per_40_with_two": float(two_rate), "fouls_per_40_season": float(normal_rate),
        "third_foul_if_played": third,
        "proxy_agreement": float(((clean.on_secs_rest_of_half > 0) == clean.played_proxy).mean()),
        "chart": chart,
    }

    train = ev[ev.season != holdout]
    model = bucket_models(train, reps)
    model["train_seasons"] = [s for s in seasons if s != holdout]
    model["outcome"] = "halftime"
    by_band = {(b["min_secs"], b["max_secs"]): b for b in model["buckets"]}
    early, late = by_band[(600, 1201)], by_band[(0, 300)]
    model["priced"] = shrinks(early, late)
    # The real test: coefficients fitted without the holdout season, applied to it.
    scored = core.score_holdout(model["all"]["coef"], core.design(train), core.design(ev[ev.season == holdout]))
    scored = {"season": holdout, "fit_seasons": model["train_seasons"], "coef": model["all"]["coef"], **scored}
    py, pd_, pz, pX, pcl = core.placebo_design(train)
    pcodes, pG = core.cluster_moments(py, pd_, pz, pX, pcl)
    placebo = fit(pG, core.resample_counts(len(pcodes), reps))
    model["placebo"] = {k: placebo[k] for k in ("n", "effect", "lo", "hi")}
    hold = bucket_models(ev[ev.season == holdout], reps)
    for b in hold["buckets"]:
        b.pop("draws")
    h = clean[clean.season == holdout]
    benched = h[h.on_secs_rest_of_half < 60]
    backtest = {
        "season": holdout, "model": hold,
        "benched": int(len(benched)),
        "benched_three_or_fewer": int((benched.final_fouls <= 3).sum()),
        "benched_fouled_out": int((benched.final_fouls >= 5).sum()),
        "played_on": int((h.on_secs_rest_of_half >= 60).sum()),
        "played_on_fouled_out": int((h[h.on_secs_rest_of_half >= 60].final_fouls >= 5).sum()),
    }

    c = ev[(ev.season == CARD["season"]) & (ev.game_id == CARD["game_id"]) & ev.athlete_display_name.str.contains(CARD["name"])]
    card = None
    if len(c) == 1:
        r = c.iloc[0]
        team = ev[(ev.season == r.season) & (ev.team_id == r.team_id)]
        card = {
            "player": r.athlete_display_name, "team": r.team_location, "date": "2024-01-16", "opponent": "Purdue",
            "secs_left_in_half": int(r.secs_left_in_half), "margin_at_foul": int(r.margin_at_foul),
            "sat": bool(not r.played_proxy), "margin_at_half": int(r.margin_at_half), "final_margin": int(r.final_margin),
            "final_fouls": int(r.final_fouls), "strength_gap": float(r.strength_gap), "team_habit": float(r.habit),
            "team_events": int(len(team)), "team_played_on": int(team.played_proxy.sum()),
            "season_fouls_per_40": float(r.season_fouls / r.season_minutes * 40),
            "on_floor_data": bool(r.has_subs),
        }

    out = {
        "source": "ESPN men's college basketball play-by-play and box scores, sportsdataverse release files",
        "seasons": seasons, "games": games, "events": int(len(ev)),
        "events_in_model": int(len(core.design(train)[0])),
        "on_floor": on_floor, "model": model, "holdout": scored, "backtest": backtest, "card": card,
        "third_foul": third_foul_block(ev, holdout), "labels_2026": labels_block(ev, holdout, reps),
    }
    out["third_foul_clock"] = third_foul_clock_block(ev, holdout, out["third_foul"]["cuts"])
    out["sat_low_risk"] = sat_low_risk_block(ev, holdout, out["third_foul_clock"])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(out, f)
    # Teams and players for the picker: the three newest model seasons, and the season being played now if its box scores are in raw.
    roster.write(raw, os.path.join(os.path.dirname(out_path), "roster.json"), roster.with_newer(raw, seasons[-3:]))
    s = dict(out); s["model"] = {"outcome": "halftime", "priced": model["priced"], "shrink": model["shrink"], "placebo": model["placebo"], "all": model["all"], "buckets": [{k: v for k, v in b.items() if k != "draws"} for b in model["buckets"]]}
    s["on_floor"] = {k: v for k, v in on_floor.items() if k != "chart"}
    print(json.dumps(s, indent=1))
    print("chart:", " ".join(f"{c['minute']}:{c['share']:.2f}" for c in chart if c["share"] is not None))
    fs = model["train_seasons"]
    print(f"Holdout {holdout}, {scored['n']} second fouls the model never saw. Outcome: margin change from the second foul to halftime.")
    print(f"  Model fitted on {fs[0]} to {fs[-1]} misses by {scored['rmse_model']:.3f} points (root mean square error).")
    print(f"  Baseline of score, clock and team strength misses by {scored['rmse_baseline']:.3f}. Saying no change misses by {scored['rmse_no_change']:.3f}.")
    for c in scored["calibration"]:
        print(f"  predicted {c['predicted']:+.2f}, actual {c['actual']:+.2f}, n={c['n']}")
    for b in model["buckets"]:
        print(f"Play-on effect to halftime, {b['label']}: {b['effect']:+.2f} points ({b['lo']:+.2f} to {b['hi']:+.2f}), n={b['n']}")
    sh = model["shrink"]
    say = {"yes": "Yes.", "no": "No, it grows.", "cannot tell": "Cannot tell. The data cannot price the call by the clock."}[sh["answer"]]
    print(f"Does the cost of playing on shrink as the half runs out? {say}")
    print(f"  Under 5 minutes minus over 10 minutes: {sh['change']:+.2f} points ({sh['lo']:+.2f} to {sh['hi']:+.2f}), {sh['draws']} resamples of whole team-seasons. "
          f"{sh['share_of_draws_not_shrinking']:.0%} of them show no shrinking.")
    zero = [b["label"] for b in model["buckets"] if not b["proven"]]
    if zero:
        print(f"Bands with no proven cost (90% range reaches zero): {'; '.join(zero)}.")
    a, pl = model["all"], model["placebo"]
    print(f"All bands together: {a['effect']:+.2f} points ({a['lo']:+.2f} to {a['hi']:+.2f}). {'This range is clear of zero.' if a['proven'] else 'This range reaches zero, so no cost is proven.'}")
    print(f"Check pointed at the margin before the foul, where playing on can have no effect: {pl['effect']:+.2f} ({pl['lo']:+.2f} to {pl['hi']:+.2f}).")

    print_numbers(out["third_foul"], out["labels_2026"])
    print_clock(out["third_foul_clock"])
    sl = out["sat_low_risk"]
    print(f"A count, not a result: in {sl['season']}, {sl['sat_low_risk']} of the {sl['sat_with_rate']} starters with a foul rate who sat (under {sl['played_on_secs']} seconds on the floor) were in a cell whose real rate was under {sl['under']:.0%}: "
          + ", ".join(f"{c['group']} {c['label']} {c['sat']} ({c['actual']:.1%})" for c in sl["cells"]) + ".")


def print_numbers(t, lab):
    te, fs = t["test"], t["fit_seasons"]
    print(f"Third foul before halftime, starters who played on ({t['played_on_secs']} seconds or more on the floor after the second foul).")
    print(f"  Fitted on {' and '.join(str(s) for s in fs)} only: {t['fit']['n']} starters from {t['fit']['games_with_subs']} games with substitution rows. Earlier seasons have none.")
    print(f"  Groups by fouls per 40 minutes in his other games: low up to {t['cuts'][0]}, middle up to {t['cuts'][1]}, high above. At least {t['min_minutes']} minutes in other games.")
    print(f"  Tested on {t['test_season']}, {te['n']} starters the fit never saw:")
    for g in te["by_group"]:
        print(f"    {g['group']}: predicted {g['predicted']:.1%}, actual {g['actual']:.1%} ({g['actual_lo']:.1%} to {g['actual_hi']:.1%}), n={g['n']}")
    print(f"  One rate for everyone ({t['baseline_rate']:.1%}) misses a group's real rate by {te['gap_before'] * 100:.1f} in 100. His own group's rate misses by {te['gap_after'] * 100:.1f}.")
    print(f"  Brier score {te['brier_model']:.4f} against {te['brier_baseline']:.4f} for one rate. All {t['test_season']} starters who played on: {te['actual_rate']:.1%}.")
    r, o, df = lab["rule"], lab["on_floor"], lab["difference"]
    print(f"Play-on effect to halftime on {lab['season']}, same {r['n']} second fouls, two ways of telling who played on:")
    print(f"  No-lineup rule: {r['effect']:+.2f} points ({r['lo']:+.2f} to {r['hi']:+.2f}). On-floor seconds: {o['effect']:+.2f} ({o['lo']:+.2f} to {o['hi']:+.2f}).")
    print(f"  On-floor minus rule: {df['effect']:+.2f} ({df['lo']:+.2f} to {df['hi']:+.2f}). The two ranges {'overlap' if lab['agree'] else 'do not overlap'}.")
    print(f"  The rule calls {lab['rule_sat']} sat, and {lab['rule_sat_but_played_on']} of them were on the floor {t['played_on_secs']} seconds or more ({lab['rule_sat_but_on_floor_at_all']} for any time at all). It calls {lab['rule_played']} played, and {lab['rule_played_but_sat']} of them were not.")


def print_clock(t):
    te, f = t["test"], t["fit"]
    label = {b["band"]: b["label"] for b in t["bands"]}
    print(f"Third foul before halftime by foul-rate group and clock, every starter who was on the floor at all after the second foul.")
    print(f"  Fitted on {' and '.join(str(s) for s in t['fit_seasons'])}: {f['n']} starters, {f['short_stays']} of them on for under 60 seconds. Tested on {t['test_season']}: {te['n']} starters, {te['short_stays']} under 60 seconds.")
    for g in te["by_group"]:
        print(f"  {g['group']}, all clock times: fitted {g['predicted']:.1%}, actual {g['actual']:.1%}, n={g['n']}")
    for c in te["cells"]:
        print(f"    {c['group']}, {label[c['band']]}: fitted {c['predicted']:.1%}, actual {c['actual']:.1%} ({c['actual_lo']:.1%} to {c['actual_hi']:.1%}), n={c['n']}")
    print(f"  Miss against each cell's real {t['test_season']} rate, in 100: one rate for everyone ({t['baseline_rate']:.1%}) {te['gap_one_rate'] * 100:.1f}, his group's rate {te['gap_group'] * 100:.1f}, group and clock {te['gap_group_and_clock'] * 100:.1f}.")
    print(f"  Brier score: one rate {te['brier_one_rate']:.4f}, group {te['brier_group']:.4f}, group and clock {te['brier_group_and_clock']:.4f}.")


if __name__ == "__main__":
    main()
