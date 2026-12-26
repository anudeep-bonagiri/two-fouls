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
    """The number the page shows beside a player: chance of a third foul before
    halftime by foul-rate group and by how many more minutes he plays. Cuts and
    rates come from the seasons before the holdout that have substitution rows.
    The holdout is only scored."""
    rows = core.stayed_on(core.with_rate(ev, MIN_OTHER_MINUTES))
    fit_rows, test_rows = rows[rows.season != holdout], rows[rows.season == holdout]
    fitted = core.third_foul_fit(fit_rows)
    for g in fitted["by_group"]:
        g["minutes_to_1_in_5"] = core.minutes_to(g["per_40"], 0.2)
    # Does the part of the half still matter once minutes are counted? Third fouls per 40 minutes on the floor, by minutes left at the second foul.
    by_clock = []
    for label, lo, hi in BUCKETS:
        r = rows[(rows.secs_left_in_half >= lo) & (rows.secs_left_in_half < hi)]
        by_clock.append({"label": label, "n": int(len(r)), "per_40": float(r.third_before_half.sum() / (r.at_risk_secs.sum() / 60) * 40),
                         "minutes_left": float(r.secs_left_in_half.mean() / 60), "minutes_played": float(r.on_secs_rest_of_half.mean() / 60)})
    # Does it matter whether he stayed on or sat first and came back? Same rate, split at his first trip to the bench.
    stayed = rows.third_before_half & (rows.unbroken_secs == rows.at_risk_secs)
    back = rows.at_risk_secs.sum() - rows.unbroken_secs.sum()
    by_stay = {"stayed_on": float(stayed.sum() / rows.unbroken_secs.sum() * core.GAME), "came_back": float((rows.third_before_half & ~stayed).sum() / back * core.GAME)}
    return {
        "fit_seasons": sorted(int(s) for s in fit_rows.season.unique()), "test_season": int(holdout),
        "min_minutes": MIN_OTHER_MINUTES, "minutes": core.MINUTES,
        "games_with_subs": int(ev[ev.has_subs & (ev.season != holdout)].game_id.nunique()),
        "fit": fitted, "test": core.third_foul_test(fitted, test_rows), "by_clock": by_clock, "by_stay": by_stay,
    }


def sat_block(ev, holdout, third):
    """A count from the fitted rates, not a result: test season starters with a
    foul rate and a minute or more left who never came back before halftime, and
    how many of them would have stayed under a 10 and a 20 in 100 chance of a
    third foul even playing every second that was left. It does not say what
    playing them would have done to the score."""
    rows = core.with_rate(ev[ev.season == holdout], MIN_OTHER_MINUTES)
    sat = rows[(rows.on_secs_rest_of_half == 0) & (rows.secs_left_in_half >= 60)]
    per_40 = core.rate_group(sat.rate, third["fit"]["cuts"]).map({g["group"]: g["per_40"] for g in third["fit"]["by_group"]}).to_numpy(float)
    chance = core.chance_by(per_40, sat.secs_left_in_half / 60)
    return {"season": int(holdout), "sat": int(len(sat)), "under_10": int((chance < 0.10).sum()), "under_20": int((chance < 0.20).sum())}


def one_effect(design, reps):
    y, d, z, X, cl = design
    codes, G = core.cluster_moments(y, d, z, X, cl)
    f = fit(G, core.resample_counts(len(codes), reps))
    return {k: f[k] for k in ("n", "effect", "lo", "hi", "proven")}


LAST_MINUTES = 2


def buzzer_block(train, reps):
    """The points model run to the final score instead of halftime, and the same
    check on both: second fouls in the last LAST_MINUTES minutes of the half,
    where playing on has almost no time to cost anything."""
    late = train[train.secs_left_in_half < LAST_MINUTES * 60]
    return {"final": one_effect(core.design(train, until="end"), reps), "last_minutes": LAST_MINUTES,
            "check_final": one_effect(core.design(late, until="end"), reps), "check_half": one_effect(core.design(late), reps)}


def early_groups(raw, season, cuts):
    """How settled a foul-rate group is on December 23: of the players with
    enough minutes by then, the share who end that season in another group."""
    b = pd.read_parquet(os.path.join(raw, f"player_box_{season}.parquet"), columns=["athlete_id", "minutes", "fouls", "game_date"])
    b = b.assign(minutes=pd.to_numeric(b.minutes, errors="coerce"), fouls=pd.to_numeric(b.fouls, errors="coerce"))
    full = b.groupby("athlete_id")[["minutes", "fouls"]].sum()
    early = b[pd.to_datetime(b.game_date) <= f"{season - 1}-12-23"].groupby("athlete_id")[["minutes", "fouls"]].sum()
    early = early[early.minutes >= MIN_OTHER_MINUTES]
    full = full.loc[early.index]
    a, z = (core.rate_group(x.fouls / x.minutes * 40, cuts) for x in (early, full))
    return {"season": int(season), "through": f"{season - 1}-12-23", "players": int(len(early)), "changed": float((a != z).mean())}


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
    parts, games, fewer = [], {}, np.zeros((2, 40))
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
        fewer += core.fewer_fouls_floor_counts(pbp, box)
        print(f"{s}: {games[s]} games, {len(ev)} two-foul starters", flush=True)
    ev = core.add_habit(pd.concat(parts, ignore_index=True))
    os.makedirs("data", exist_ok=True)
    ev.drop(columns=["intervals"]).to_parquet("data/events.parquet")

    # On-floor facts, from seasons with substitution rows.
    subs = ev[ev.has_subs]
    clean = subs[subs.clean]
    chart = core.floor_share_by_minute(clean)
    for row, on, n in zip(chart, *fewer):
        row["fewer"], row["fewer_n"] = (on / n if n else None), int(n)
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
    out["sat"] = sat_block(ev, holdout, out["third_foul"])
    out["buzzer"] = buzzer_block(train, reps)
    out["early_groups"] = early_groups(raw, holdout, out["third_foul"]["fit"]["cuts"])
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
    s, z, g = out["sat"], out["buzzer"], out["early_groups"]
    print(f"A count from the fitted rates, not a result: in {s['season']}, {s['sat']} starters with a foul rate and a minute or more left never came back before halftime. Even playing every second left, {s['under_10']} had under a 10% chance of a third foul and {s['under_20']} under 20%.")
    r = lambda x: f"{x['effect']:+.2f} points ({x['lo']:+.2f} to {x['hi']:+.2f})"
    print(f"Points model run to the final score: {r(z['final'])}. The check, second fouls in the last {z['last_minutes']} minutes of the half: {r(z['check_final'])} to the final score, {r(z['check_half'])} to halftime.")
    print(f"Foul-rate groups on {g['through']}: {g['changed']:.0%} of {g['players']} players with {MIN_OTHER_MINUTES} minutes by then ended the season in another group.")
    print("chart, starters with fewer than two fouls:", " ".join(f"{c['minute']}:{c['fewer']:.2f}" for c in chart if c["fewer"] is not None))


def print_numbers(t, lab):
    te, f = t["test"], t["fit"]
    print("Third foul before halftime, by foul-rate group and by more minutes on the floor. Every starter who was on the floor at all after the second foul.")
    print(f"  Fitted on {' and '.join(str(s) for s in t['fit_seasons'])} only: {f['n']} starters, {f['thirds']} third fouls in {f['floor_minutes']:.0f} minutes on the floor, from {t['games_with_subs']} games with substitution rows. Earlier seasons have none.")
    print(f"  Groups by fouls per 40 minutes in his other games: low up to {f['cuts'][0]}, middle up to {f['cuts'][1]}, high above. At least {t['min_minutes']} minutes in other games.")
    print(f"  Tested on {t['test_season']}: {te['n']} starters the fit never saw. The real share is the Kaplan-Meier curve.")
    for g, h in zip(f["by_group"], te["by_group"]):
        print(f"    {g['group']}: {g['per_40']:.2f} third fouls per 40 minutes on the floor (real {h['per_40']:.2f}), 1 in 5 after {g['minutes_to_1_in_5']:.1f} minutes")
        for p in h["points"]:
            print(f"      {p['minutes']} more minutes: fitted {p['fitted']:.1%}, real {p['actual']:.1%} ({p['actual_lo']:.1%} to {p['actual_hi']:.1%}), {p['still_on']} starters still on")
    print(f"  Average miss over groups and minutes, in 100: his group's rate {te['gap_group'] * 100:.1f}, one rate for everyone ({f['per_40']:.2f}) {te['gap_one_rate'] * 100:.1f}.")
    print(f"  Third fouls per 40 minutes on the floor: {t['by_stay']['stayed_on']:.2f} before he first came out, {t['by_stay']['came_back']:.2f} after he came back.")
    for c in t["by_clock"]:
        print(f"    second foul with {c['label']}: {c['per_40']:.2f} third fouls per 40 minutes on the floor, {c['minutes_played']:.1f} minutes played of {c['minutes_left']:.1f} left, n={c['n']}")
    r, o, df = lab["rule"], lab["on_floor"], lab["difference"]
    print(f"Play-on effect to halftime on {lab['season']}, same {r['n']} second fouls, two ways of telling who played on:")
    print(f"  No-lineup rule: {r['effect']:+.2f} points ({r['lo']:+.2f} to {r['hi']:+.2f}). On-floor seconds: {o['effect']:+.2f} ({o['lo']:+.2f} to {o['hi']:+.2f}).")
    print(f"  On-floor minus rule: {df['effect']:+.2f} ({df['lo']:+.2f} to {df['hi']:+.2f}). The two ranges {'overlap' if lab['agree'] else 'do not overlap'}.")
    print(f"  The rule calls {lab['rule_sat']} sat, and {lab['rule_sat_but_played_on']} of them were on the floor {core.PLAYED_ON_SECS} seconds or more ({lab['rule_sat_but_on_floor_at_all']} for any time at all). It calls {lab['rule_played']} played, and {lab['rule_played_but_sat']} of them were not.")


if __name__ == "__main__":
    main()
