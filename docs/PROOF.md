# Proof it runs

Recorded runs on the real data.

## 2026-12-23 21:37 PASS command: `.venv/bin/python -I spike/spike.py data/raw`
Commit: no commit yet
Exit 0 in 2 s
```
season 2015: 5280 games, first value after 0.3s
  (1) foul rows that name the player: 99.9% of 196680  PASS
  (2) starters with a second foul in the first half, with clock time: 14130  PASS
  (3) games with substitution rows: 0 of 5280 (0%)  FAIL
season 2024: 6151 games, first value after 0.5s
  (1) foul rows that name the player: 99.9% of 206379  PASS
  (2) starters with a second foul in the first half, with clock time: 14042  PASS
  (3) games with substitution rows: 0 of 6151 (0%)  FAIL
  hand check, Indiana vs Purdue 2024-01-16: Mackenzie Mgbako second foul with 15:30 left in the half, margin -2, rule says sat until halftime, halftime margin -22, final margin -21, final fouls 2
season 2025: 6136 games, first value after 1.0s
  (1) foul rows that name the player: 99.9% of 204379  PASS
  (2) starters with a second foul in the first half, with clock time: 13791  PASS
  (3) games with substitution rows: 1586 of 6136 (26%)  FAIL
  on-floor records make sense for 3437 of 3457 of those starters (99%)
  lineup-free rule (named in a play before halftime = played) agrees with substitution records: 82.3%
    rule says sat: 2038, of which really on the floor at some point: 607 (median 36s)
    rule says played: 1399, of which never on the floor: 2
season 2026: 6275 games, first value after 2.1s
  (1) foul rows that name the player: 99.9% of 216131  PASS
  (2) starters with a second foul in the first half, with clock time: 14890  PASS
  (3) games with substitution rows: 6275 of 6275 (100%)  PASS
  on-floor records make sense for 14772 of 14890 of those starters (99%)
  lineup-free rule (named in a play before halftime = played) agrees with substitution records: 83.1%
    rule says sat: 8159, of which really on the floor at some point: 2486 (median 35s)
    rule says played: 6613, of which never on the floor: 7
seasons checked: [2015, 2024, 2025, 2026]
seasons that pass all three checks (with substitution rows): [2026]
seasons that pass checks 1 and 2 (lineup-free rule usable): [2015, 2024, 2025, 2026]
total time 2.1s
SPIKE PASS
```

## 2026-12-26 14:00 PASS command: `.venv/bin/python -I checks/numbers.py`
Commit: a477e18
Exit 0 in 1 s
```
ok numbers: third foul by minutes on the floor, 2026, n=8550: his group's rate misses the real share by 2.3 in 100, one rate for all by 6.4; 2203 of 5039 who never came back were under 20% for all the time left; 2026 effect rule -0.46 vs on-floor -0.27, agree=True
```
