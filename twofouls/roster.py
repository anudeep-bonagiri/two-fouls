"""Teams and players for the picker on the page, from the box scores.
Usage: python twofouls/roster.py data/raw web/data/roster.json [season ...]

For each season and team: every player with MIN_MINUTES or more, his season
minutes and his season fouls, then the names of those who played less. The
page turns minutes and fouls into fouls per 40 minutes and a foul-rate group,
and says "not enough minutes" for the rest. Teams with fewer than MIN_GAMES box scores are left
out. In a season still being played the bar is half the games of the busiest
team, when that is lower. MIN_MINUTES matches the minutes a player needs before the third foul fit
gives him a foul rate."""
import json, os, sys

import pandas as pd

MIN_GAMES = 15
MIN_MINUTES = 100
SEASONS = [2024, 2025, 2026, 2027]


def season_roster(box):
    b = box.assign(minutes=pd.to_numeric(box.minutes, errors="coerce"), fouls=pd.to_numeric(box.fouls, errors="coerce"))
    b = b.dropna(subset=["athlete_id", "team_location", "minutes"])
    games = b.groupby("team_id").game_id.nunique()
    b = b[b.team_id.isin(games[games >= min(MIN_GAMES, games.max() // 2)].index)]
    p = b.groupby(["team_id", "athlete_id"]).agg(
        team=("team_location", "last"), name=("athlete_display_name", "last"),
        minutes=("minutes", "sum"), fouls=("fouls", "sum")).reset_index()
    p = p[(p.minutes >= 1) & p.name.notna()].sort_values(["team", "team_id", "minutes", "name"], ascending=[True, True, False, True])
    return [[team, [[r.name, int(r.minutes), int(r.fouls)] for r in g.itertuples() if r.minutes >= MIN_MINUTES],
             [r.name for r in g.itertuples() if r.minutes < MIN_MINUTES]] for (team, _), g in p.groupby(["team", "team_id"], sort=True)]


def build(raw, seasons=SEASONS):
    """through: the date of the newest box score in each season, so the page
    can say how far a season still being played has got."""
    out = {"min_games": MIN_GAMES, "min_minutes": MIN_MINUTES, "seasons": {}, "through": {}}
    for s in seasons:
        box = pd.read_parquet(os.path.join(raw, f"player_box_{s}.parquet"))
        out["seasons"][str(s)] = season_roster(box)
        out["through"][str(s)] = str(pd.to_datetime(box.game_date).max().date())
    return out


def with_newer(raw, seasons):
    """The seasons given, plus any newer season whose box scores are in raw."""
    have = sorted(int(f[len("player_box_"):-len(".parquet")]) for f in os.listdir(raw) if f.startswith("player_box_"))
    return list(seasons) + [s for s in have if s > max(seasons)]


def write(raw, out_path, seasons=SEASONS):
    out = build(raw, seasons)
    with open(out_path, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    return out


if __name__ == "__main__":
    out = write(sys.argv[1], sys.argv[2], [int(s) for s in sys.argv[3:]] or SEASONS)
    for s, teams in out["seasons"].items():
        print(f"{s}: {len(teams)} teams, {sum(len(t[1]) for t in teams)} players")
