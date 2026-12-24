# Proof it runs live

Newest last. Each entry is a real run of the sponsor's tech in this project.
- `hack prove -- <command>` runs the command with .env.local loaded and records what it printed.
- `hack prove --saw "what you saw"` records a run only a person can do: a camera on your face, a phone, a device.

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
