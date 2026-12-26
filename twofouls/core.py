"""Core logic for Two Fouls. Pure functions over pandas frames.

Input is ESPN men's college basketball play-by-play and player box scores,
one parquet file per season, from the sportsdataverse release files.
"""
import numpy as np
import pandas as pd

PBP_COLS = [
    "game_id", "game_play_number", "type_text", "period_number",
    "start_game_seconds_remaining", "home_score", "away_score",
    "athlete_id_1", "athlete_id_2", "home_team_id", "away_team_id",
    "sub_in_player_id", "sub_out_player_id",
]
BOX_COLS = [
    "game_id", "athlete_id", "athlete_display_name", "team_id",
    "team_location", "opponent_team_id", "minutes", "fouls", "starter",
    "team_score", "opponent_team_score", "home_away",
]
HALF = 1200  # seconds in a half
GAME = 2400  # seconds in regulation


def load_season(raw_dir, season):
    pbp = pd.read_parquet(f"{raw_dir}/play_by_play_{season}.parquet", columns=PBP_COLS)
    box = pd.read_parquet(f"{raw_dir}/player_box_{season}.parquet", columns=BOX_COLS)
    return pbp, box


def number_fouls(pbp):
    """Personal foul rows with n = that player's foul count in the game so far."""
    pf = pbp[(pbp.type_text == "PersonalFoul") & pbp.athlete_id_1.notna()]
    pf = pf.sort_values(["game_id", "game_play_number"]).copy()
    pf["n"] = pf.groupby(["game_id", "athlete_id_1"]).cumcount() + 1
    return pf


def last_play_first_half(pbp):
    """For each (game, player): lowest seconds-remaining of any first half play
    that names him. Substitution rows do not count as plays."""
    p1 = pbp[(pbp.period_number == 1) & (pbp.type_text != "Substitution")]
    a = p1[["game_id", "athlete_id_1", "start_game_seconds_remaining"]].rename(columns={"athlete_id_1": "athlete_id"})
    b = p1[["game_id", "athlete_id_2", "start_game_seconds_remaining"]].rename(columns={"athlete_id_2": "athlete_id"})
    long = pd.concat([a, b]).dropna(subset=["athlete_id"])
    out = long.groupby(["game_id", "athlete_id"]).start_game_seconds_remaining.min()
    return out.rename("last_play_secs").reset_index()


def second_foul_events(pbp, box):
    """One row per starter who picked up his second personal foul in the first half.

    played_proxy is the lineup-free rule: he is named in at least one play
    between his second foul and halftime.
    """
    pf = number_fouls(pbp)
    two = pf[(pf.n == 2) & (pf.period_number == 1)].rename(columns={"athlete_id_1": "athlete_id"})
    two = two[["game_id", "athlete_id", "start_game_seconds_remaining", "home_score", "away_score"]]
    two = two.rename(columns={"start_game_seconds_remaining": "foul_secs"})
    three = pf[(pf.n == 3) & (pf.period_number == 1)][["game_id", "athlete_id_1"]]
    three = three.rename(columns={"athlete_id_1": "athlete_id"}).assign(third_before_half=True)

    b = box[box.starter.fillna(False).astype(bool)].drop_duplicates(["game_id", "athlete_id"])
    ev = two.merge(b, on=["game_id", "athlete_id"], how="inner")
    ev = ev.merge(three, on=["game_id", "athlete_id"], how="left")
    ev["third_before_half"] = ev.third_before_half.fillna(False).astype(bool)
    ev = ev.merge(last_play_first_half(pbp), on=["game_id", "athlete_id"], how="left")
    ev["played_proxy"] = ev.last_play_secs < ev.foul_secs

    sign = np.where(ev.home_away == "home", 1, -1)
    ev["margin_at_foul"] = sign * (ev.home_score - ev.away_score)
    half = (pbp[pbp.period_number == 1].sort_values("game_play_number")
            .groupby("game_id")[["home_score", "away_score"]].last())
    half_margin = (half.home_score - half.away_score).rename("hm")
    ev = ev.merge(half_margin, on="game_id", how="left")
    ev["margin_at_half"] = sign * ev.hm
    ev["final_margin"] = ev.team_score - ev.opponent_team_score
    ev["secs_left_in_half"] = ev.foul_secs - HALF
    ev["final_fouls"] = pd.to_numeric(ev.fouls, errors="coerce")
    return ev.drop(columns=["hm", "home_score", "away_score", "fouls"])


def on_intervals(subs, foul_elapsed=None):
    """Turn one starter's substitution records into on-floor intervals.

    subs: list of (elapsed_seconds, "in" or "out") in game order.
    Returns a list of (start, end) in elapsed seconds over regulation, or None
    when the records are unclean (out while off, in while on, or off the floor
    at the moment of his own foul).
    """
    on, start, out = True, 0, []
    for t, kind in subs:
        t = min(t, GAME)
        if kind == "out":
            if not on:
                return None
            out.append((start, t))
            on = False
        else:
            if on:
                return None
            on, start = True, t
    if on:
        out.append((start, GAME))
    if foul_elapsed is not None and not any(s <= foul_elapsed <= e for s, e in out):
        return None
    return out


def overlap(intervals, lo, hi):
    return sum(max(0, min(e, hi) - max(s, lo)) for s, e in intervals)


def sub_records(pbp):
    """Dict of (game_id, athlete_id) -> list of (elapsed, kind) for regulation."""
    s = pbp[(pbp.type_text == "Substitution") & (pbp.period_number <= 2)].sort_values(["game_id", "game_play_number"])
    s = s.assign(elapsed=GAME - s.start_game_seconds_remaining)
    recs = {}
    for kind, col in (("in", "sub_in_player_id"), ("out", "sub_out_player_id")):
        part = s[s[col].notna()]
        for g, a, t, n in zip(part.game_id, part[col], part.elapsed, part.game_play_number):
            recs.setdefault((g, a), []).append((n, t, kind))
    return {k: [(t, kind) for _, t, kind in sorted(v)] for k, v in recs.items()}


def add_on_floor(ev, pbp):
    """Add on-floor seconds from substitution records where the game has them.

    has_subs: the game has substitution rows. clean: his records make sense.
    """
    games_with_subs = set(pbp.loc[pbp.type_text == "Substitution", "game_id"].unique())
    recs = sub_records(pbp)
    rows = []
    for g, a, fs in zip(ev.game_id, ev.athlete_id, ev.foul_secs):
        has = g in games_with_subs
        iv = on_intervals(recs.get((g, a), []), GAME - fs) if has else None
        if iv is None:
            rows.append((has, False, np.nan, np.nan, None))
        else:
            fe = GAME - fs
            rows.append((has, True, overlap(iv, fe, HALF), overlap(iv, HALF, GAME), iv))
    out = ev.copy()
    out["has_subs"], out["clean"], out["on_secs_rest_of_half"], out["on_secs_second_half"], out["intervals"] = zip(*rows) if rows else ([], [], [], [], [])
    return out


def floor_share_by_minute(ev):
    """Share of two-foul starters on the floor in each minute of regulation,
    counting a player only in minutes that start after his second foul."""
    on = np.zeros(40)
    n = np.zeros(40)
    for fs, iv in zip(ev.foul_secs, ev.intervals):
        if iv is None:
            continue
        fe = GAME - fs
        for m in range(40):
            if m * 60 < fe:
                continue
            mid = m * 60 + 30
            n[m] += 1
            on[m] += any(s <= mid < e for s, e in iv)
    return [{"minute": m, "share": (on[m] / n[m]) if n[m] else None, "n": int(n[m])} for m in range(40)]


def team_strength(box):
    """Per team and game: the team's average final margin in its other games."""
    g = box.drop_duplicates(["game_id", "team_id"])[["game_id", "team_id", "opponent_team_id", "team_score", "opponent_team_score"]].copy()
    g["m"] = g.team_score - g.opponent_team_score
    tot = g.groupby("team_id").m.agg(["sum", "count"])
    g = g.join(tot, on="team_id")
    g["own_strength"] = np.where(g["count"] > 1, (g["sum"] - g.m) / (g["count"] - 1).clip(lower=1), np.nan)
    opp = g[["game_id", "team_id", "own_strength"]].rename(columns={"team_id": "opponent_team_id", "own_strength": "opp_strength"})
    g = g.merge(opp, on=["game_id", "opponent_team_id"], how="left")
    g["strength_gap"] = g.own_strength - g.opp_strength
    return g[["game_id", "team_id", "strength_gap"]]


def add_habit(ev, min_other=5, played="played_proxy", out="habit"):
    """Coach habit: how often this team played two-foul starters on in its
    other games that season. Every second foul from the same game is left
    out, not only the row's own, and the team needs min_other other games
    with a two-foul starter. played names the column that says who played on,
    out the column to write."""
    team, game = ["season", "team_id"], ["season", "team_id", "game_id"]
    val = ev[played].astype(float)
    t_sum, t_n = val.groupby([ev[c] for c in team]).transform("sum"), val.groupby([ev[c] for c in team]).transform("size")
    g_sum, g_n = val.groupby([ev[c] for c in game]).transform("sum"), val.groupby([ev[c] for c in game]).transform("size")
    other_games = ev.groupby(team).game_id.transform("nunique") - 1
    ev = ev.copy()
    ev[out] = np.where(other_games >= min_other, (t_sum - g_sum) / (t_n - g_n).clip(lower=1), np.nan)
    return ev


def _ols(X, y):
    return np.linalg.lstsq(X, y, rcond=None)[0]


def iv_effect(y, d, z, X):
    """Two stage least squares for one treatment d with one instrument z.
    X holds the controls and must include a constant column.
    Returns (effect of d, full second stage coefficients [d, X...])."""
    Zm = np.column_stack([z, X])
    d_hat = Zm @ _ols(Zm, d)
    beta = _ols(np.column_stack([d_hat, X]), y)
    return beta[0], beta


def naive_effect(y, d, X):
    return _ols(np.column_stack([d, X]), y)[0]


USABLE = ["habit", "strength_gap", "margin_at_half", "margin_at_foul"]


def design(ev, played="played_proxy", habit="habit"):
    """Outcome, treatment, instrument and controls for the points model.
    played and habit name the columns that say who played on and how often
    his team plays two-foul starters on.

    Outcome: change in the team's margin from the second foul to halftime.
    Controls: constant, strength gap scaled by the share of the game that is
    left before halftime, margin at the foul, share of the half left.
    """
    e = ev.dropna(subset=[habit] + USABLE[1:])
    y = (e.margin_at_half - e.margin_at_foul).to_numpy(float)
    d = e[played].to_numpy(float)
    z = e[habit].to_numpy(float)
    X = np.column_stack([
        np.ones(len(e)),
        (e.strength_gap * e.secs_left_in_half / GAME).to_numpy(float),
        e.margin_at_foul.to_numpy(float),
        (e.secs_left_in_half / HALF).to_numpy(float),
    ])
    clusters = (e.season.astype(str) + "_" + e.team_id.astype(str)).to_numpy()
    return y, d, z, X, clusters


def predict(coef, d, X):
    """Margin change the fitted model expects. coef is [d, X...] as returned
    by iv_effect. Nothing is fitted here."""
    coef = np.asarray(coef, float)
    return coef[0] * d + X @ coef[1:]


def rmse(pred, y):
    return float(np.sqrt(np.mean((np.asarray(pred) - np.asarray(y)) ** 2)))


def calibration(pred, y, groups=5):
    """Rows sorted by prediction and cut into equal groups: mean predicted
    and mean actual in each."""
    order = np.argsort(pred, kind="stable")
    return [{"predicted": float(pred[i].mean()), "actual": float(y[i].mean()), "n": int(len(i))}
            for i in np.array_split(order, groups)]


def score_holdout(coef, train, hold):
    """Score coefficients fitted on train against rows of a season they never
    saw. The baseline is least squares on the controls alone (score, clock,
    team strength), also fitted on train only. train and hold are the tuples
    design() returns."""
    yt, _, _, Xt, _ = train
    y, d, _, X, _ = hold
    base = _ols(Xt, yt)
    pred = predict(coef, d, X)
    return {
        "n": int(len(y)),
        "rmse_model": rmse(pred, y),
        "rmse_baseline": rmse(X @ base, y),
        "rmse_no_change": rmse(np.zeros(len(y)), y),
        "mean_error": float((pred - y).mean()),
        "baseline_coef": [float(b) for b in base],
        "calibration": calibration(pred, y),
    }


def cluster_moments(y, d, z, X, clusters, codes=None):
    """Per team-season sums of cross products of [y, d, z, X]. Every fit here
    is a function of these sums, so resampling whole team-seasons is a weighted
    sum of them and thousands of draws are cheap.
    Returns (codes, G) with G of shape (team-seasons, k, k). Pass codes to keep
    the same team-season order for a subset of rows."""
    W = np.column_stack([y, d, z, X])
    if codes is None:
        codes = np.unique(clusters)
    inv = np.searchsorted(codes, clusters)
    G = np.zeros((len(codes), W.shape[1], W.shape[1]))
    np.add.at(G, inv, W[:, :, None] * W[:, None, :])
    return codes, G


def iv_from_moments(G):
    """Same numbers as iv_effect, from summed cross products. One instrument
    for one treatment, so two stage least squares is (Z'R)^-1 Z'y."""
    k = G.shape[-1]
    zx, dx = [2] + list(range(3, k)), [1] + list(range(3, k))
    return np.linalg.solve(G[..., zx, :][..., :, dx], G[..., zx, 0][..., None])[..., 0]


def naive_from_moments(G):
    k = G.shape[-1]
    dx = [1] + list(range(3, k))
    return np.linalg.solve(G[..., dx, :][..., :, dx], G[..., dx, 0][..., None])[..., 0]


def resample_counts(n_clusters, reps=2000, seed=7):
    """How many times each team-season is drawn in each resample."""
    rng = np.random.default_rng(seed)
    out = np.zeros((reps, n_clusters))
    for r in range(reps):
        out[r] = np.bincount(rng.integers(0, n_clusters, n_clusters), minlength=n_clusters)
    return out


def resampled(G, counts):
    """Summed cross products for each resample: shape (reps, k, k)."""
    return np.tensordot(counts, G, axes=1)


def band_difference(early, late, lo_q=5, hi_q=95):
    """Does the play-on effect shrink from the early band to the late band?
    early and late are effect draws from the same resamples, so the difference
    is taken draw by draw. The answer is "yes" or "no" only when the 90% range
    of late minus early stays on one side of zero after rounding to the one
    decimal the page shows. Otherwise it is "cannot tell"."""
    diff = np.asarray(late, float) - np.asarray(early, float)
    lo, hi = float(np.percentile(diff, lo_q)), float(np.percentile(diff, hi_q))
    answer = "yes" if clears_zero(lo, hi) and lo > 0 else "no" if clears_zero(lo, hi) else "cannot tell"
    return {"lo": lo, "hi": hi, "answer": answer, "share_of_draws_not_shrinking": float((diff <= 0).mean()), "draws": int(len(diff))}


def clears_zero(lo, hi):
    """A range counts as clear of zero only if it still is after rounding to
    one decimal, the precision the page prints. A range that ends at 0.0 moves
    across zero with the resampling seed, so it is not proof."""
    return bool(round(lo, 1) > 0 or round(hi, 1) < 0)


def placebo_design(ev):
    """Same test pointed at the past: the margin the team had built before the
    second foul. Playing on afterwards cannot cause it, so a clear effect here
    means coach habit is tied to something else about the team."""
    e = ev.dropna(subset=USABLE)
    y = e.margin_at_foul.to_numpy(float)
    d = e.played_proxy.to_numpy(float)
    z = e.habit.to_numpy(float)
    X = np.column_stack([
        np.ones(len(e)),
        (e.strength_gap * (GAME - e.foul_secs) / GAME).to_numpy(float),
        (e.secs_left_in_half / HALF).to_numpy(float),
    ])
    clusters = (e.season.astype(str) + "_" + e.team_id.astype(str)).to_numpy()
    return y, d, z, X, clusters


PLAYED_ON_SECS = 60
GROUPS = ["low", "middle", "high"]


def played_on_with_rate(ev, min_minutes, min_secs=PLAYED_ON_SECS):
    """Starters who played on (min_secs or more on the floor between the
    second foul and halftime, from clean substitution records), with each
    player's fouls per 40 minutes in his other games that season. The game
    itself is left out of the rate, so the third foul being predicted is never
    part of it. Players with fewer than min_minutes in other games are dropped.
    The rule looks at floor time only, never at whether he fouled. Keeping a
    short stay only when it ended in a third foul makes every rate too high.
    min_secs=1 keeps every starter who was on the floor at all."""
    e = ev[ev.clean & (ev.on_secs_rest_of_half >= min_secs)].copy()
    other_min = e.season_minutes - pd.to_numeric(e.minutes, errors="coerce")
    e["rate"] = (e.season_fouls - e.final_fouls) / other_min * 40
    return e[(other_min >= min_minutes) & e.rate.notna()]


def rate_group(rate, cuts):
    """low: at or under the first cut. middle: up to the second. high: above."""
    return pd.cut(rate, [-1, cuts[0], cuts[1], 1e9], labels=GROUPS).astype(str)


def third_foul_fit(rows):
    """Cut the fit rows into three equal groups by foul rate and take each
    group's share with a third foul before halftime. Nothing here may see the
    test season. Cuts are rounded to one decimal so the page can print them."""
    cuts = [round(float(rows.rate.quantile(q)), 1) for q in (1 / 3, 2 / 3)]
    g = rows.groupby(rate_group(rows.rate, cuts)).third_before_half.agg(["mean", "size"])
    return {
        "cuts": cuts, "n": int(len(rows)), "baseline_rate": float(rows.third_before_half.mean()),
        "by_group": [{"group": k, "n": int(g.loc[k, "size"]), "rate": float(g.loc[k, "mean"])} for k in GROUPS],
    }


def third_foul_test(fitted, rows):
    """Score the fitted group rates on rows of a season they never saw.
    gap_before: how far the one rate for everyone is from each group's real
    rate, weighted by group size. gap_after: the same for the group's own
    fitted rate. Brier: mean squared miss per player, lower is better."""
    pred = {b["group"]: b["rate"] for b in fitted["by_group"]}
    base = fitted["baseline_rate"]
    grp = rate_group(rows.rate, fitted["cuts"])
    y = rows.third_before_half.to_numpy(float)
    p = grp.map(pred).to_numpy(float)
    out, before, after = [], 0.0, 0.0
    for k in GROUPS:
        yk = y[(grp == k).to_numpy()]
        n, actual = len(yk), float(yk.mean()) if len(yk) else float("nan")
        half = 1.645 * (actual * (1 - actual) / n) ** 0.5 if n else float("nan")
        out.append({"group": k, "n": int(n), "predicted": pred[k], "actual": actual, "actual_lo": actual - half, "actual_hi": actual + half})
        before += abs(base - actual) * n
        after += abs(pred[k] - actual) * n
    return {
        "n": int(len(y)), "actual_rate": float(y.mean()),
        "brier_model": float(((p - y) ** 2).mean()), "brier_baseline": float(((base - y) ** 2).mean()),
        "gap_before": before / len(y), "gap_after": after / len(y), "by_group": out,
    }


CLOCK_BANDS = [("over10", "more than 10 minutes left", 600, 1201), ("5to10", "5 to 10 minutes left", 300, 600), ("under5", "under 5 minutes left", 0, 300)]


def clock_band(secs_left):
    """The band of the half the second foul came in, by seconds left."""
    out = pd.Series("", index=secs_left.index)
    for key, _, lo, hi in CLOCK_BANDS:
        out[(secs_left >= lo) & (secs_left < hi)] = key
    return out


def _cells(rows, cuts):
    """One row of 0/1 flags per starter: constant, middle, high, 5 to 10, under 5."""
    g, b = rate_group(rows.rate, cuts), clock_band(rows.secs_left_in_half)
    X = np.column_stack([np.ones(len(rows)), g == "middle", g == "high", b == "5to10", b == "under5"]).astype(float)
    return g, b, X


def _logit_fit(X, y, steps=50):
    """Plain logistic regression by Newton steps. No penalty."""
    w = np.zeros(X.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-X @ w))
        # lstsq, not solve: a group or band with no rows leaves its term at zero instead of failing.
        step = np.linalg.lstsq(X.T @ (X * (p * (1 - p))[:, None]), X.T @ (y - p), rcond=None)[0]
        w += step
        if np.abs(step).max() < 1e-10:
            break
    return w


def third_foul_clock_fit(rows, cuts):
    """Chance of a third foul before halftime by foul-rate group and by the
    clock band of the second foul. A logistic fit with one term per group and
    one per band, so each of the nine cells borrows from the whole fit season
    instead of standing on its own 200 or so starters. Rows are every starter
    who was on the floor at all (played_on_with_rate with min_secs=1). Nothing
    here may see the test season."""
    g, b, X = _cells(rows, cuts)
    y = rows.third_before_half.to_numpy(float)
    w = _logit_fit(X, y)
    p = 1 / (1 + np.exp(-X @ w))
    cells = []
    for k in GROUPS:
        for key, label, _, _ in CLOCK_BANDS:
            m = ((g == k) & (b == key)).to_numpy()
            cells.append({"group": k, "band": key, "label": label, "n": int(m.sum()), "rate": float(p[m][0]) if m.any() else float("nan"),
                          "counted": float(y[m].mean()) if m.any() else float("nan")})
    return {
        "cuts": list(cuts), "coef": [float(v) for v in w], "n": int(len(rows)), "baseline_rate": float(y.mean()),
        "by_group": [{"group": k, "n": int((g == k).sum()), "rate": float(y[(g == k).to_numpy()].mean())} for k in GROUPS],
        "cells": cells,
    }


def third_foul_clock_test(fitted, rows):
    """Score the fitted cells on a season they never saw, next to one rate for
    everyone and to the group's all-clock rate. gap: how far each prediction is
    from a cell's real rate, weighted by cell size. Brier: mean squared miss
    per player, lower is better."""
    g, b, X = _cells(rows, fitted["cuts"])
    y = rows.third_before_half.to_numpy(float)
    p = 1 / (1 + np.exp(-X @ np.array(fitted["coef"])))
    base = fitted["baseline_rate"]
    pg = g.map({x["group"]: x["rate"] for x in fitted["by_group"]}).to_numpy(float)
    cells, gap = [], {"one_rate": 0.0, "group": 0.0, "group_and_clock": 0.0}
    for c in fitted["cells"]:
        m = ((g == c["group"]) & (b == c["band"])).to_numpy()
        n = int(m.sum())
        actual = float(y[m].mean()) if n else float("nan")
        half = 1.645 * (actual * (1 - actual) / n) ** 0.5 if n else float("nan")
        cells.append({"group": c["group"], "band": c["band"], "n": n, "predicted": c["rate"], "actual": actual, "actual_lo": actual - half, "actual_hi": actual + half})
        if n:
            gap["one_rate"] += abs(base - actual) * n
            gap["group"] += abs(pg[m][0] - actual) * n
            gap["group_and_clock"] += abs(c["rate"] - actual) * n
    by_group = []
    for x in fitted["by_group"]:
        m = (g == x["group"]).to_numpy()
        by_group.append({"group": x["group"], "n": int(m.sum()), "predicted": x["rate"], "actual": float(y[m].mean()) if m.any() else float("nan")})
    return {
        "n": int(len(y)), "actual_rate": float(y.mean()),
        "brier_one_rate": float(((base - y) ** 2).mean()), "brier_group": float(((pg - y) ** 2).mean()), "brier_group_and_clock": float(((p - y) ** 2).mean()),
        "gap_one_rate": gap["one_rate"] / len(y), "gap_group": gap["group"] / len(y), "gap_group_and_clock": gap["group_and_clock"] / len(y),
        "by_group": by_group, "cells": cells,
    }
