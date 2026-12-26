import numpy as np
import pandas as pd

from twofouls import core, planning


def fake_groups(rates, n=20000, seed=3):
    """Starters who foul at a known rate per 40 minutes and come out at random."""
    rng = np.random.default_rng(seed)
    out = []
    for r in rates:
        third, leaves = rng.exponential(40 / r, n), rng.uniform(0, 14, n)
        out.append((np.round(np.minimum(third, leaves) * 60) / 60, third <= leaves))
    return out


def test_learn_raise_finds_a_known_gap():
    fitted = [1.2, 1.6, 2.8]
    assert abs(planning.learn_raise(fake_groups([r * 1.2 for r in fitted]), fitted) - 1.2) < 0.03
    assert abs(planning.learn_raise(fake_groups(fitted), fitted) - 1.0) < 0.03


def test_score_checks_the_minutes_it_gives_out():
    fitted, true = [1.2, 1.6, 2.8], [1.44, 1.92, 3.36]
    s = planning.score(fake_groups(true), fitted, true)
    assert s["gap_fitted"] > 0.02 and abs(s["gap_planned"]) < 0.01 and s["miss_planned"] < s["miss_fitted"]
    assert s["real_above_fitted"] == 15
    for r in s["risk_check"]:
        assert abs(r["real"] - r["risk"]) < 0.015
    assert planning.verdict(s)["passed"]


def test_verdict_fails_rates_that_read_low():
    fitted = [1.2, 1.6, 2.8]
    s = planning.score(fake_groups([r * 1.3 for r in fitted]), fitted, fitted)
    v = planning.verdict(s)
    assert not v["passed"] and not v["gap"] and not v["at_20"]


def rows(sat_minutes, back_minutes):
    n = len(sat_minutes) + len(back_minutes)
    return pd.DataFrame({
        "minutes": sat_minutes + back_minutes, "season_games": 11, "season_minutes": [m + 300 for m in sat_minutes + back_minutes],
        "secs_left_in_half": 660, "on_secs_rest_of_half": [0] * len(sat_minutes) + [200] * len(back_minutes),
        "final_fouls": [5] + [2] * (n - 1), "rate": 3.0})


def test_sitting_compares_with_each_players_usual_minutes():
    b = planning.sitting(rows([20, 22, 24, 22], [27, 25, 26, 26]))[0]
    assert (b["sat"], b["came_back"]) == (4, 4)
    assert abs(b["minutes_less"] - 4.0) < 1e-9
    assert b["fouled_out_sat"] == 0.25 and b["fouled_out_came_back"] == 0


def test_prize_counts_only_those_who_never_came_back():
    p = planning.prize(rows([20, 22, 24, 22], [27, 25]), [2.9, 3.8], [1.4, 1.9, 3.3])
    assert p["sat"] == 4 and p["minutes_left"] == 11
    at20 = next(r for r in p["by_risk"] if r["risk"] == 0.20)
    assert at20["whole_half"] == 0 and abs(at20["minutes_each"] - core.minutes_to(1.9, 0.2)) < 1e-9
