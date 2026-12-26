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
    three = pf[(pf.n == 3) & (pf.period_number == 1)][["game_id", "athlete_id_1", "start_game_seconds_remaining"]]
    three = three.rename(columns={"athlete_id_1": "athlete_id", "start_game_seconds_remaining": "third_secs"})

    b = box[box.starter.fillna(False).astype(bool)].drop_duplicates(["game_id", "athlete_id"])
    ev = two.merge(b, on=["game_id", "athlete_id"], how="inner")
    ev = ev.merge(three, on=["game_id", "athlete_id"], how="left")
    ev["third_before_half"] = ev.third_secs.notna()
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
    at_risk_secs: seconds on the floor from the second foul to the third foul,
    or to halftime when there is no third. unbroken_secs: the part of it
    before he first came out.
    """
    games_with_subs = set(pbp.loc[pbp.type_text == "Substitution", "game_id"].unique())
    recs = sub_records(pbp)
    rows = []
    for g, a, fs, ts in zip(ev.game_id, ev.athlete_id, ev.foul_secs, ev.third_secs):
        has = g in games_with_subs
        iv = on_intervals(recs.get((g, a), []), GAME - fs) if has else None
        if iv is None:
            rows.append((has, False, np.nan, np.nan, np.nan, np.nan, None))
        else:
            fe = GAME - fs
            end = HALF if np.isnan(ts) else GAME - ts
            first = [x for x in iv if x[0] <= fe < x[1]]
            rows.append((has, True, overlap(iv, fe, HALF), overlap(iv, HALF, GAME), overlap(iv, fe, end), overlap(first, fe, end), iv))
    out = ev.copy()
    out["has_subs"], out["clean"], out["on_secs_rest_of_half"], out["on_secs_second_half"], out["at_risk_secs"], out["unbroken_secs"], out["intervals"] = zip(*rows) if rows else ([],) * 7
    return out


def floor_share_by_minute(ev):
    """Share of two-foul starters on the floor at each minute mark of
    regulation, counting a player only once he has his second foul. Minute 19
    is 1:00 left in the first half, minute 20 is the start of the second."""
    on, n = np.zeros(40), np.zeros(40)
    for fs, iv in zip(ev.foul_secs, ev.intervals):
        if iv is None:
            continue
        for m in range(40):
            if m * 60 >= GAME - fs:
                n[m] += 1
                on[m] += any(s <= m * 60 < e for s, e in iv)
    return [{"minute": m, "share": (on[m] / n[m]) if n[m] else None, "n": int(n[m])} for m in range(40)]


def fewer_fouls_floor_counts(pbp, box):
    """The comparison for the board: starters who did not have two first half
    fouls yet, at the same minute marks, from the same games. Returns (on, n),
    40 counts each. After halftime it is everyone who came out of the first half
    with none or one."""
    games = set(pbp.loc[pbp.type_text == "Substitution", "game_id"].unique())
    pf = number_fouls(pbp)
    two = pf[(pf.n == 2) & (pf.period_number == 1)]
    second = dict(zip(zip(two.game_id, two.athlete_id_1), GAME - two.start_game_seconds_remaining))
    recs = sub_records(pbp)
    b = box[box.starter.fillna(False).astype(bool) & box.game_id.isin(games)].drop_duplicates(["game_id", "athlete_id"])
    on, n = np.zeros(40), np.zeros(40)
    for key in zip(b.game_id, b.athlete_id):
        iv = on_intervals(recs.get(key, []))
        if iv is None:
            continue
        for m in range(40):
            if m * 60 < second.get(key, np.inf):
                n[m] += 1
                on[m] += any(s <= m * 60 < e for s, e in iv)
    return on, n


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


def design(ev, played="played_proxy", habit="habit", until="half"):
    """Outcome, treatment, instrument and controls for the points model.
    played and habit name the columns that say who played on and how often
    his team plays two-foul starters on.

    Outcome: change in the team's margin from the second foul to halftime, or
    to the final score with until="end".
    Controls: constant, strength gap scaled by the share of the game that is
    left before then, margin at the foul, share of the half left.
    """
    end, secs = ("margin_at_half", "secs_left_in_half") if until == "half" else ("final_margin", "foul_secs")
    e = ev.dropna(subset=[habit, end] + USABLE[1:])
    y = (e[end] - e.margin_at_foul).to_numpy(float)
    d = e[played].to_numpy(float)
    z = e[habit].to_numpy(float)
    X = np.column_stack([
        np.ones(len(e)),
        (e.strength_gap * e[secs] / GAME).to_numpy(float),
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
MINUTES = [2, 4, 6, 8, 10]  # more minutes on the floor a coach can pick


def with_rate(ev, min_minutes):
    """Starters with clean substitution records and their fouls per 40 minutes
    in their other games that season. The game itself is left out of the rate,
    so the third foul being predicted is never part of it. Players with fewer
    than min_minutes in other games are dropped."""
    e = ev[ev.clean].copy()
    other_min = e.season_minutes - pd.to_numeric(e.minutes, errors="coerce")
    e["rate"] = (e.season_fouls - e.final_fouls) / other_min * 40
    return e[(other_min >= min_minutes) & e.rate.notna()]


def stayed_on(rows):
    """Starters who were on the floor at all after the second foul. The rule
    looks at floor time, never at whether he fouled."""
    return rows[(rows.on_secs_rest_of_half > 0)]


def rate_group(rate, cuts):
    """low: at or under the first cut. middle: up to the second. high: above."""
    return pd.cut(rate, [-1, cuts[0], cuts[1], 1e9], labels=GROUPS).astype(str)


def chance_by(per_40, minutes):
    """Chance of a third foul within so many more minutes on the floor, when
    fouls come at a steady rate: 1 - exp(-rate x minutes)."""
    return 1 - np.exp(-np.asarray(per_40, float) * np.asarray(minutes, float) / 40)


def minutes_to(per_40, chance):
    """The other way round: how many more minutes until the chance is reached."""
    return float(-np.log(1 - chance) / per_40 * 40)


def third_foul_fit(rows):
    """Cut the fit rows into three equal groups by foul rate. Each group gets
    one number: third fouls per 40 minutes on the floor with two fouls. Time
    on the bench does not count and neither does time after the third foul, so
    a starter who came straight out adds only the seconds he played. This is an
    exponential survival model fitted by maximum likelihood. Nothing here may
    see the test season. Cuts are rounded to one decimal so the page can print
    them."""
    cuts = [round(float(rows.rate.quantile(q)), 1) for q in (1 / 3, 2 / 3)]
    per_40 = lambda r: float(r.third_before_half.sum() / (r.at_risk_secs.sum() / 60) * 40)
    g = rate_group(rows.rate, cuts)
    out = {"cuts": cuts, "n": int(len(rows)), "thirds": int(rows.third_before_half.sum()), "floor_minutes": float(rows.at_risk_secs.sum() / 60), "per_40": per_40(rows), "by_group": []}
    for k in GROUPS:
        r = rows[g == k]
        out["by_group"].append({"group": k, "n": int(len(r)), "thirds": int(r.third_before_half.sum()), "floor_minutes": float(r.at_risk_secs.sum() / 60), "per_40": per_40(r)})
    return out


def kaplan_meier(minutes, third, at, z=1.645):
    """Real share with a third foul by each number of minutes on the floor. A
    starter counts until his third foul, or until he came out for good or the
    half ended. Returns (share, lo, hi, starters still on the floor) for each
    entry of at, with a 90% range from Greenwood's formula."""
    t, y = np.asarray(minutes, float), np.asarray(third, bool)
    times = np.unique(t[y])
    n = np.array([(t >= u).sum() for u in times], float)
    d = np.array([((t == u) & y).sum() for u in times], float)
    out = []
    for m in at:
        k = times <= m
        s = float(np.prod(1 - d[k] / n[k]))
        se = s * float(np.sum(d[k] / (n[k] * np.maximum(n[k] - d[k], 1)))) ** 0.5
        out.append((1 - s, max(0.0, 1 - s - z * se), min(1.0, 1 - s + z * se), int((t >= m).sum())))
    return out


def third_foul_test(fitted, rows):
    """Score the fitted rates on a season they never saw. For each group and
    each number of minutes: the fitted chance next to the real share from the
    Kaplan-Meier curve. gap_group: the average distance between the two,
    weighted by group size. gap_one_rate: the same for one rate for everyone."""
    g = rate_group(rows.rate, fitted["cuts"])
    out, own, one = [], 0.0, 0.0
    for f in fitted["by_group"]:
        r = rows[g == f["group"]]
        real = kaplan_meier(r.at_risk_secs / 60, r.third_before_half, MINUTES)
        points = [{"minutes": m, "fitted": float(chance_by(f["per_40"], m)), "actual": a, "actual_lo": lo, "actual_hi": hi, "still_on": left}
                  for m, (a, lo, hi, left) in zip(MINUTES, real)]
        own += len(r) * float(np.mean([abs(p["fitted"] - p["actual"]) for p in points]))
        one += len(r) * float(np.mean([abs(float(chance_by(fitted["per_40"], p["minutes"])) - p["actual"]) for p in points]))
        out.append({"group": f["group"], "n": int(len(r)), "per_40": float(r.third_before_half.sum() / (r.at_risk_secs.sum() / 60) * 40), "points": points})
    return {"n": int(len(rows)), "thirds": int(rows.third_before_half.sum()), "gap_group": own / len(rows), "gap_one_rate": one / len(rows), "by_group": out}
