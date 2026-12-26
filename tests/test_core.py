import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
import pytest
from twofouls import core

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "raw")


def play(n, kind, period, secs, home, away, a1=None, a2=None, sub_in=None, sub_out=None, game=1):
    return dict(game_id=game, game_play_number=n, type_text=kind, period_number=period,
                start_game_seconds_remaining=secs, home_score=home, away_score=away,
                athlete_id_1=a1, athlete_id_2=a2, home_team_id=10, away_team_id=20,
                sub_in_player_id=sub_in, sub_out_player_id=sub_out)


def box_row(athlete, starter=True, home_away="home", fouls=2, game=1):
    return dict(game_id=game, athlete_id=athlete, athlete_display_name=f"P{athlete}", team_id=10 if home_away == "home" else 20,
                team_location="T", opponent_team_id=20, minutes=30, fouls=fouls, starter=starter,
                team_score=70, opponent_team_score=60, home_away=home_away)


def small_game():
    pbp = pd.DataFrame([
        play(1, "PersonalFoul", 1, 2300, 2, 0, a1=1.0),
        play(2, "PersonalFoul", 1, 2100, 5, 9, a1=1.0),                  # player 1: second foul, 15:00 left in half
        play(3, "Substitution", 1, 2100, 5, 9, a1=1.0, sub_out=1.0),
        play(4, "PersonalFoul", 1, 2000, 5, 9, a1=2.0),
        play(5, "PersonalFoul", 1, 1900, 7, 9, a1=2.0),                  # player 2: second foul, plays on
        play(6, "JumpShot", 1, 1500, 9, 9, a1=2.0),
        play(7, "PersonalFoul", 1, 1300, 9, 11, a1=2.0),                 # player 2: third before half
        play(8, "PersonalFoul", 1, 1250, 9, 11, a1=3.0),
        play(9, "End Period", 1, 1200, 20, 15),
        play(10, "Substitution", 2, 1200, 20, 15, a1=1.0, sub_in=1.0),
        play(11, "PersonalFoul", 2, 900, 30, 30, a1=3.0),                # player 3: second foul is in the second half
        play(-2, "PersonalFoul", 1, 2390, 0, 0, a1=4.0), play(-1, "PersonalFoul", 1, 2380, 0, 0, a1=4.0),  # bench player
    ])
    box = pd.DataFrame([box_row(1.0), box_row(2.0, fouls=4), box_row(3.0), box_row(4.0, starter=False)])
    return pbp, box


def test_second_foul_events_counts_only_first_half_starters():
    ev = core.second_foul_events(*small_game()).set_index("athlete_id")
    assert sorted(ev.index) == [1.0, 2.0]
    assert ev.loc[1.0, "secs_left_in_half"] == 900
    assert ev.loc[1.0, "margin_at_foul"] == -4
    assert ev.loc[1.0, "margin_at_half"] == 5
    assert ev.loc[1.0, "final_margin"] == 10


def test_lineup_free_rule_and_third_foul():
    ev = core.second_foul_events(*small_game()).set_index("athlete_id")
    assert not ev.loc[1.0, "played_proxy"] and ev.loc[2.0, "played_proxy"]
    assert ev.loc[2.0, "third_before_half"] and not ev.loc[1.0, "third_before_half"]


def test_away_team_margin_is_flipped():
    pbp, box = small_game()
    box.loc[box.athlete_id == 1.0, "home_away"] = "away"
    ev = core.second_foul_events(pbp, box).set_index("athlete_id")
    assert ev.loc[1.0, "margin_at_foul"] == 4


def test_on_intervals():
    assert core.on_intervals([]) == [(0, 2400)]
    assert core.on_intervals([(300, "out"), (1200, "in")]) == [(0, 300), (1200, 2400)]
    assert core.on_intervals([(300, "in")]) is None                    # in while already on
    assert core.on_intervals([(300, "out"), (400, "out")]) is None     # out while off
    assert core.on_intervals([(300, "out"), (900, "in")], foul_elapsed=600) is None  # fouled while off
    assert core.overlap([(0, 300), (1200, 2400)], 200, 1300) == 200


def test_add_on_floor_and_chart():
    pbp, box = small_game()
    ev = core.add_on_floor(core.second_foul_events(pbp, box), pbp).set_index("athlete_id")
    assert ev.loc[1.0, "clean"] and ev.loc[1.0, "on_secs_rest_of_half"] == 0
    assert ev.loc[1.0, "on_secs_second_half"] == 1200
    assert ev.loc[2.0, "on_secs_rest_of_half"] == 700
    chart = core.floor_share_by_minute(ev.reset_index())
    assert chart[4]["n"] == 0                  # before either second foul
    assert chart[10]["share"] == 0.5           # one sat, one played
    assert chart[25]["share"] == 1.0           # both back after halftime


def test_habit_leaves_out_own_game():
    # Rows 0 and 1 are two starters from the same game. Neither may count toward the other's habit.
    ev = pd.DataFrame({"season": 2024, "team_id": 1, "game_id": [1, 1, 2, 3, 4, 5, 6, 7],
                       "played_proxy": [True, True, False, False, False, False, False, True]})
    h = core.add_habit(ev, min_other=5).habit
    assert h.iloc[0] == pytest.approx(1 / 6) and h.iloc[1] == pytest.approx(1 / 6)
    assert h.iloc[2] == pytest.approx(3 / 7) and h.iloc[7] == pytest.approx(2 / 7)
    # Five other second fouls are not enough. It takes five other games.
    few = pd.DataFrame({"season": 2024, "team_id": 1, "game_id": [1, 1, 1, 2, 2, 2, 3], "played_proxy": True})
    assert core.add_habit(few, min_other=5).habit.isna().all()


def test_team_strength_leaves_out_own_game():
    box = pd.DataFrame([
        dict(game_id=1, team_id=1, opponent_team_id=2, team_score=80, opponent_team_score=70),
        dict(game_id=1, team_id=2, opponent_team_id=1, team_score=70, opponent_team_score=80),
        dict(game_id=2, team_id=1, opponent_team_id=2, team_score=60, opponent_team_score=66),
        dict(game_id=2, team_id=2, opponent_team_id=1, team_score=66, opponent_team_score=60),
    ])
    s = core.team_strength(box).set_index(["game_id", "team_id"]).strength_gap
    assert s.loc[(1, 1)] == -12 and s.loc[(2, 1)] == 20


def test_iv_recovers_true_effect_when_naive_is_biased():
    rng = np.random.default_rng(0)
    n = 60000
    z = rng.uniform(0, 1, n)            # coach habit
    trust = rng.normal(0, 1, n)         # hidden: coach trusts this player tonight
    d = (z + 0.5 * trust + rng.normal(0, 0.3, n) > 0.5).astype(float)
    y = 2.0 * d + 3.0 * trust + rng.normal(0, 5, n)
    X = np.ones((n, 1))
    tau, _ = core.iv_effect(y, d, z, X)
    assert abs(tau - 2.0) < 0.4
    assert core.naive_effect(y, d, X) > 3.5


def design_rows():
    return pd.DataFrame({
        "season": 2026, "team_id": [1, 1, 2, 2], "habit": [0.2, 0.2, 0.8, np.nan], "strength_gap": [4.0, 4.0, -4.0, 0.0],
        "margin_at_foul": [-4, 2, 0, 1], "margin_at_half": [5, 1, -3, 1], "final_margin": [30, 30, 30, 30],
        "secs_left_in_half": [900, 300, 600, 600], "foul_secs": [2100, 1500, 1800, 1800], "played_proxy": [False, True, True, True],
    })


def test_design_outcome_is_margin_change_to_halftime():
    y, d, z, X, cl = core.design(design_rows())
    assert list(y) == [9, -1, -3]                       # the row with no habit is dropped, the final score is not used
    assert list(d) == [0, 1, 1]
    assert list(X[0]) == [1, 4.0 * 900 / 2400, -4, 0.75]


def test_score_holdout_applies_given_coefficients_and_fits_nothing_on_holdout():
    rng = np.random.default_rng(1)
    def rows(n, shift):
        X = np.column_stack([np.ones(n), rng.normal(0, 1, n)])
        d = (rng.uniform(0, 1, n) > 0.5).astype(float)
        y = -1.0 * d + 2.0 * X[:, 1] + shift + rng.normal(0, 0.1, n)
        return y, d, None, X, None
    train, hold = rows(4000, 0.0), rows(1000, 3.0)      # the held-out season sits 3 points higher
    coef = [-1.0, 0.0, 2.0]
    h = core.score_holdout(coef, train, hold)
    assert list(core.predict(coef, np.array([1.0]), np.array([[1.0, 2.0]]))) == [3.0]
    assert h["n"] == 1000 and sum(c["n"] for c in h["calibration"]) == 1000
    assert h["mean_error"] == pytest.approx(-3.0, abs=0.05)   # the shift is missed, so nothing was refitted
    assert h["rmse_model"] == pytest.approx(3.0, abs=0.05)
    assert h["rmse_model"] < h["rmse_baseline"]               # the baseline does not know who played on
    p = [c["predicted"] for c in h["calibration"]]
    assert p == sorted(p)


def noisy_rows(n=3000, seed=2):
    rng = np.random.default_rng(seed)
    z = rng.uniform(0, 1, n)
    d = (z + rng.normal(0, 0.4, n) > 0.5).astype(float)
    X = np.column_stack([np.ones(n), rng.normal(0, 1, n)])
    y = -0.5 * d + X[:, 1] + rng.normal(0, 3, n)
    return y, d, z, X, rng.integers(0, 60, n).astype(str)


def test_moments_give_the_same_fit_as_least_squares():
    y, d, z, X, cl = noisy_rows()
    codes, G = core.cluster_moments(y, d, z, X, cl)
    assert core.iv_from_moments(G.sum(0)) == pytest.approx(core.iv_effect(y, d, z, X)[1])
    assert core.naive_from_moments(G.sum(0))[0] == pytest.approx(core.naive_effect(y, d, X))
    m = X[:, 1] > 0                                         # a subset keeps the same team-season order
    assert core.cluster_moments(y[m], d[m], z[m], X[m], cl[m], codes)[1].shape == G.shape


def test_resampling_draws_whole_team_seasons():
    y, d, z, X, cl = noisy_rows()
    codes, G = core.cluster_moments(y, d, z, X, cl)
    counts = core.resample_counts(len(codes), reps=20, seed=3)
    assert counts.shape == (20, len(codes)) and (counts.sum(1) == len(codes)).all()
    c = counts[0].astype(int)
    idx = np.concatenate([np.repeat(np.flatnonzero(cl == code), k) for code, k in zip(codes, c)])
    by_rows = core.iv_effect(y[idx], d[idx], z[idx], X[idx])[1]
    assert core.iv_from_moments(core.resampled(G, counts)[0]) == pytest.approx(by_rows)


def test_band_difference_needs_a_range_clear_of_zero():
    rng = np.random.default_rng(4)
    early = rng.normal(-1.0, 0.2, 4000)
    assert core.band_difference(early, early + rng.normal(0.8, 0.1, 4000))["answer"] == "yes"
    assert core.band_difference(early, early - rng.normal(0.8, 0.1, 4000))["answer"] == "no"
    noisy = core.band_difference(early, rng.normal(-0.7, 0.3, 4000))    # late looks smaller, but the range includes zero
    assert noisy["answer"] == "cannot tell" and noisy["lo"] < 0 < noisy["hi"]
    assert 0 < noisy["share_of_draws_not_shrinking"] < 0.5
    # The old rule said yes whenever the late range included zero. A late band as large as the early one is not shrinking.
    same = core.band_difference(early, rng.normal(-1.0, 0.8, 4000))
    assert same["answer"] == "cannot tell"


def test_a_range_that_ends_at_zero_is_not_proof():
    assert core.clears_zero(-0.49, -0.06) and core.clears_zero(0.06, 0.4)
    assert not core.clears_zero(-0.49, -0.004)             # prints as 0.0, and crosses zero with another seed
    assert not core.clears_zero(-0.49, 0.02)


@pytest.mark.skipif(not os.path.exists(f"{RAW}/play_by_play_2024.parquet"), reason="raw 2024 season not downloaded")
def test_real_game_indiana_purdue_2024():
    pbp, box = core.load_season(RAW, 2024)
    ev = core.second_foul_events(pbp[pbp.game_id == 401600335], box[box.game_id == 401600335])
    r = ev[ev.athlete_display_name == "Mackenzie Mgbako"].iloc[0]
    assert r.secs_left_in_half == 930 and r.margin_at_foul == -2
    assert not r.played_proxy and r.final_margin == -21 and r.final_fouls == 2


def foul_rows(season, rate, third, n, secs=300.0):
    """n starters on the floor for secs after the second foul, each with the given foul rate in other games. The first third of them get a third foul at the end of it."""
    return pd.DataFrame(dict(season=season, clean=True, on_secs_rest_of_half=secs, at_risk_secs=secs, minutes=30.0, final_fouls=3.0,
                             season_minutes=430.0, season_fouls=3.0 + rate * 10, third_before_half=[i < third for i in range(n)]))


def test_time_at_risk_stops_at_the_third_foul_and_skips_the_bench():
    pbp, box = small_game()
    ev = core.add_on_floor(core.second_foul_events(pbp, box), pbp).set_index("athlete_id")
    assert ev.loc[2.0, "at_risk_secs"] == 600 and ev.loc[2.0, "on_secs_rest_of_half"] == 700   # second foul at 1900, third at 1300, half ends at 1200
    assert ev.loc[1.0, "at_risk_secs"] == 0                                                      # came straight out


def test_board_counts_exact_minute_marks_and_starters_with_fewer_fouls_apart():
    pbp, box = small_game()
    ev = core.add_on_floor(core.second_foul_events(pbp, box), pbp)
    chart = {r["minute"]: r for r in core.floor_share_by_minute(ev)}
    assert chart[4]["n"] == 0 and chart[5]["n"] == 1 and chart[9]["n"] == 2        # second fouls at 5:00 and 8:20 into the game
    assert chart[19]["share"] == 0.5 and chart[20]["share"] == 1.0                  # player 1 sits until halftime, then both play
    on, n = core.fewer_fouls_floor_counts(pbp, box)
    assert n[4] == 3 and n[5] == 2 and n[9] == 1 and n[20] == 1 and on[20] == 1     # player 3 gets his second in the second half


def test_design_can_run_to_the_final_score():
    ev = pd.DataFrame(dict(season=2015, team_id=1, played_proxy=[True, False], habit=0.5, strength_gap=4.0, margin_at_half=[3, 1], margin_at_foul=[1, 1],
                           final_margin=[9, -2], secs_left_in_half=600, foul_secs=1800))
    assert core.design(ev)[0].tolist() == [2, 0] and core.design(ev)[3][0, 1] == 1.0
    assert core.design(ev, until="end")[0].tolist() == [8, -3] and core.design(ev, until="end")[3][0, 1] == 3.0


def test_foul_rate_leaves_out_the_game_itself_and_needs_minutes_and_clean_records():
    ev = foul_rows(2025, 4.0, 1, 2)
    ev.loc[1, ["season_minutes", "season_fouls"]] = [100.0, 9.0]        # 70 other minutes: too few
    unclean = foul_rows(2025, 4.0, 0, 1).assign(clean=False)
    rows = core.with_rate(pd.concat([ev, unclean], ignore_index=True), 100)
    assert len(rows) == 1
    assert rows.rate.iloc[0] == pytest.approx(4.0)   # (43 - 3) fouls in (430 - 30) minutes, per 40


def test_who_stayed_on_does_not_depend_on_whether_he_fouled():
    ev = pd.concat([foul_rows(2025, 4.0, 0, 3), foul_rows(2025, 4.0, 1, 1, secs=20.0), foul_rows(2025, 4.0, 0, 1, secs=20.0), foul_rows(2025, 4.0, 0, 1, secs=0.0)], ignore_index=True)
    rows = core.stayed_on(ev)
    assert len(rows) == 5 and rows.third_before_half.sum() == 1   # both 20 second stays are in, fouled or not. The one who sat is out.
    assert len(core.stayed_on(ev.assign(third_before_half=~ev.third_before_half))) == 5


def test_chance_goes_up_with_minutes_and_minutes_to_turns_it_round():
    c = core.chance_by(2.0, [2, 4, 8])
    assert c[0] < c[1] < c[2] and core.chance_by(2.0, 0) == 0
    assert core.chance_by(2.0, core.minutes_to(2.0, 0.2)) == pytest.approx(0.2)


def test_kaplan_meier_counts_a_starter_only_while_he_is_on_the_floor():
    # Ten starters. Two foul at minute 2. Four come out clean at minute 3. One of the four left fouls at minute 5.
    share = core.kaplan_meier([2, 2, 3, 3, 3, 3, 5, 6, 6, 6], [1, 1, 0, 0, 0, 0, 1, 0, 0, 0], [1, 2, 5])
    assert [s[0] for s in share] == pytest.approx([0, 0.2, 1 - 0.8 * 0.75])
    assert [s[3] for s in share] == [10, 10, 4]
    assert share[1][1] < 0.2 < share[1][2]


def test_third_foul_rates_are_fitted_on_one_season_and_only_scored_on_the_other():
    fit = pd.concat([foul_rows(2025, 2.0, 5, 100), foul_rows(2025, 3.0, 10, 100), foul_rows(2025, 5.0, 20, 100)], ignore_index=True)
    test = pd.concat([foul_rows(2026, 2.0, 5, 100), foul_rows(2026, 3.0, 10, 100), foul_rows(2026, 5.0, 40, 100)], ignore_index=True)
    fitted = core.third_foul_fit(core.stayed_on(core.with_rate(fit, 100)))
    c = fitted["cuts"]
    assert 2.0 <= c[0] < 3.0 <= c[1] < 5.0
    assert [b["per_40"] for b in fitted["by_group"]] == pytest.approx([5 / 500 * 40, 10 / 500 * 40, 20 / 500 * 40])   # third fouls over 100 stays of 5 minutes
    t = core.third_foul_test(fitted, core.stayed_on(core.with_rate(test, 100)))
    assert [(b["group"], b["n"]) for b in t["by_group"]] == [("low", 100), ("middle", 100), ("high", 100)]
    high = t["by_group"][2]
    assert high["per_40"] == pytest.approx(40 / 500 * 40)
    assert high["points"][1]["fitted"] == pytest.approx(1 - np.exp(-20 / 500 * 4))   # from 2025, not refitted
    assert high["points"][2]["actual"] == pytest.approx(0.4)                          # by minute 6 all 40 have fouled
    assert t["gap_group"] < t["gap_one_rate"]


def test_design_and_habit_take_the_on_floor_label():
    ev = pd.DataFrame(dict(season=2026, team_id=1, game_id=range(8), played_proxy=[True, False] * 4, played_floor=[False] * 6 + [True] * 2,
                           strength_gap=1.0, margin_at_half=3, margin_at_foul=1, secs_left_in_half=600))
    ev = core.add_habit(ev, played="played_floor", out="habit_floor")
    assert ev.habit_floor.iloc[0] == pytest.approx(2 / 7) and ev.habit_floor.iloc[7] == pytest.approx(1 / 7)
    _, d, z, _, _ = core.design(ev, "played_floor", "habit_floor")
    assert d.tolist() == [0.0] * 6 + [1.0] * 2 and z[0] == pytest.approx(2 / 7)


def test_roster_splits_players_by_minutes_and_keeps_real_teams():
    from twofouls import roster
    rows = []
    for g in range(roster.MIN_GAMES):
        rows.append({"game_id": g, "team_id": 1, "team_location": "Home U", "athlete_id": 10, "athlete_display_name": "Big Minutes", "minutes": "30", "fouls": "3"})
        rows.append({"game_id": g, "team_id": 1, "team_location": "Home U", "athlete_id": 11, "athlete_display_name": "Few Minutes", "minutes": "2", "fouls": "1"})
    rows.append({"game_id": 0, "team_id": 2, "team_location": "One Game College", "athlete_id": 20, "athlete_display_name": "Visitor", "minutes": "200", "fouls": "4"})
    out = roster.season_roster(pd.DataFrame(rows))
    assert out == [["Home U", [["Big Minutes", 30 * roster.MIN_GAMES, 3 * roster.MIN_GAMES]], ["Few Minutes"]]]
