"""Build every number the site shows, from the raw season files.

Usage: python -I twofouls/build.py <raw_dir> <out_json> [seasons...]
The last season given is held out for the backtest.
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
from twofouls import core

BUCKETS = [("more than 10 minutes left in the half", 600, 1201), ("5 to 10 minutes left", 300, 600), ("under 5 minutes left", 0, 300)]
CARD = {"season": 2024, "game_id": 401600335, "name": "Mgbako"}


def pct(a, q):
    return float(np.percentile(a, q))


def fit(y, d, z, X, clusters, reps):
    """IV effect with a 90% range, the naive effect, and coefficient draws."""
    tau, beta = core.iv_effect(y, d, z, X)
    draws = core.bootstrap(lambda i: core.iv_effect(y[i], d[i], z[i], X[i])[1], clusters, reps)
    naive = core.naive_effect(y, d, X)
    nd = core.bootstrap(lambda i: core.naive_effect(y[i], d[i], X[i]), clusters, reps)
    Zm = np.column_stack([z, X])
    first = float(np.linalg.lstsq(Zm, d, rcond=None)[0][0])
    return {
        "n": int(len(y)), "team_seasons": int(len(set(clusters))),
        "effect": float(tau), "lo": pct(draws[:, 0], 5), "hi": pct(draws[:, 0], 95),
        "naive": float(naive), "naive_lo": pct(nd, 5), "naive_hi": pct(nd, 95),
        "first_stage": first, "share_played": float(d.mean()),
        "coef": [float(b) for b in beta],
        "draws": [[round(float(v), 4) for v in row] for row in draws],
    }


def bucket_models(ev, reps):
    y, d, z, X, cl = core.design(ev)
    left = X[:, 3] * core.HALF
    out = {"all": fit(y, d, z, X, cl, reps)}
    out["all"].pop("draws")
    out["buckets"] = []
    for label, lo, hi in BUCKETS:
        m = (left >= lo) & (left < hi)
        f = fit(y[m], d[m], z[m], X[m], cl[m], reps)
        f.update(label=label, min_secs=lo, max_secs=hi)
        out["buckets"].append(f)
    return out


def shrinks(early, late):
    """The rule in docs/DECISIONS.md: the play-on effect counts as shrinking
    when the under 5 minute range includes zero, or its size is under half of
    the over 10 minute effect."""
    return bool((late["lo"] <= 0 <= late["hi"]) or abs(late["effect"]) < 0.5 * abs(early["effect"]))


def main():
    raw, out_path = sys.argv[1], sys.argv[2]
    seasons = [int(s) for s in sys.argv[3:]] or [2015, 2016, 2017, 2018, 2019, 2020, 2022, 2023, 2024, 2025, 2026]
    reps = int(os.environ.get("TWOFOULS_REPS", "300"))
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
    placebo = fit(*core.placebo_design(train), reps)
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
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(out, f)
    s = dict(out); s["model"] = {"outcome": "halftime", "priced": model["priced"], "placebo": model["placebo"], "all": model["all"], "buckets": [{k: v for k, v in b.items() if k != "draws"} for b in model["buckets"]]}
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
    print("Does the cost of playing on shrink as the half runs out? " + ("Yes." if model["priced"] else "No. The data cannot price the call."))
    zero = [b["label"] for b in model["buckets"] if b["lo"] <= 0 <= b["hi"]]
    if zero:
        print(f"Bands whose 90% range includes zero, so no cost is proven there: {'; '.join(zero)}.")
    a, pl = model["all"], model["placebo"]
    print(f"All bands together: {a['effect']:+.2f} points ({a['lo']:+.2f} to {a['hi']:+.2f}). Check pointed at the margin before the foul: {pl['effect']:+.2f} ({pl['lo']:+.2f} to {pl['hi']:+.2f}).")


if __name__ == "__main__":
    main()
