"""Spike: prove the data can answer the two-foul question. No key needed.

Usage: python -I spike/spike.py <raw_dir> [seasons...]
Downloads nothing. Run scripts/fetch.sh first. Exits non-zero if a check fails.
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pandas as pd
from twofouls import core

t0 = time.time()
raw = sys.argv[1] if len(sys.argv) > 1 else "data/raw"
seasons = [int(s) for s in sys.argv[2:]] or [2015, 2024, 2025, 2026]
missing = [y for y in seasons if not os.path.exists(f"{raw}/play_by_play_{y}.parquet")]
if missing:
    print(f"MISSING: no play-by-play file for {missing} in {raw}. Run: sh scripts/fetch.sh")
    sys.exit(2)

passed_all, lineup_free_ok = [], []
for y in seasons:
    pbp, box = core.load_season(raw, y)
    fouls = pbp[pbp.type_text == "PersonalFoul"]
    named = fouls.athlete_id_1.notna().mean()
    ev = core.add_on_floor(core.second_foul_events(pbp, box), pbp)
    games = pbp.game_id.nunique()
    sub_games = pbp.loc[pbp.type_text == "Substitution", "game_id"].nunique()
    c1, c2, c3 = named > 0.95, len(ev) > 1000, sub_games / games > 1 / 3
    print(f"season {y}: {games} games, first value after {time.time()-t0:.1f}s")
    print(f"  (1) foul rows that name the player: {named:.1%} of {len(fouls)}  {'PASS' if c1 else 'FAIL'}")
    print(f"  (2) starters with a second foul in the first half, with clock time: {len(ev)}  {'PASS' if c2 else 'FAIL'}")
    print(f"  (3) games with substitution rows: {sub_games} of {games} ({sub_games/games:.0%})  {'PASS' if c3 else 'FAIL'}")
    if c1 and c2:
        lineup_free_ok.append(y)
    if c1 and c2 and c3:
        passed_all.append(y)
    s = ev[ev.has_subs]
    if len(s):
        cl = s[s.clean]
        truth = cl.on_secs_rest_of_half > 0
        agree = (truth == cl.played_proxy).mean()
        print(f"  on-floor records make sense for {len(cl)} of {len(s)} of those starters ({len(cl)/len(s):.0%})")
        print(f"  lineup-free rule (named in a play before halftime = played) agrees with substitution records: {agree:.1%}")
        print(f"    rule says sat: {(~cl.played_proxy).sum()}, of which really on the floor at some point: {(truth & ~cl.played_proxy).sum()} (median {cl[truth & ~cl.played_proxy].on_secs_rest_of_half.median():.0f}s)")
        print(f"    rule says played: {cl.played_proxy.sum()}, of which never on the floor: {(~truth & cl.played_proxy).sum()}")
    if y == 2024:
        g = ev[(ev.game_id == 401600335) & (ev.athlete_display_name.str.contains("Mgbako"))]
        if len(g) != 1:
            print("  hand check FAIL: Mgbako's second foul not found in Indiana vs Purdue"); sys.exit(1)
        r = g.iloc[0]
        left = int(r.secs_left_in_half)
        print(f"  hand check, Indiana vs Purdue 2024-01-16: {r.athlete_display_name} second foul with {left//60}:{left%60:02d} left in the half, margin {int(r.margin_at_foul)}, rule says {'played' if r.played_proxy else 'sat'} until halftime, halftime margin {int(r.margin_at_half)}, final margin {int(r.final_margin)}, final fouls {int(r.final_fouls)}")

print(f"seasons checked: {seasons}")
print(f"seasons that pass all three checks (with substitution rows): {passed_all}")
print(f"seasons that pass checks 1 and 2 (lineup-free rule usable): {lineup_free_ok}")
print(f"total time {time.time()-t0:.1f}s")
if not lineup_free_ok:
    print("KILL: fouls cannot be tied to players."); sys.exit(1)
if len(lineup_free_ok) < 3 and len(passed_all) < 3:
    print("KILL: fewer than three usable seasons."); sys.exit(1)
print("SPIKE PASS")
