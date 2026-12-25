# Two Fouls

For college basketball coaches with no analytics staff: sit or play your starter with two fouls, in points.

## What runs today

- `sh scripts/fetch.sh` downloads men's college basketball play-by-play and box scores (ESPN data, sportsdataverse release files) for 11 seasons, 2015 to 2026 without 2021. About 800 MB.
- `.venv/bin/python -I spike/spike.py data/raw` checks that fouls name the player, that a starter's second foul can be timed, and that substitution records exist.
- `.venv/bin/python -I twofouls/build.py data/raw web/data/model.json` builds every number the site shows.
- `.venv/bin/python -I -m pytest -q tests` runs the tests for the core logic.
- `cd web && npm install && npx next build` builds the one page as a static site in `web/out`.

Setup: `uv venv .venv && uv pip install --python .venv/bin/python pandas pyarrow numpy pytest`

## What the page shows

1. The bench board: the share of two-foul starters on the floor in each minute of the game. Step the clock past halftime and it jumps from 23% to 95%. The headline states the jump.
2. One sentence on points: what playing a two-foul starter on is worth by halftime, 2015 to 2025, with its range and one call word. Today the call is "Too close to call". Next to it, how far the model misses the halftime margin on 2026, with and without the play-on term.
3. One real moment: Indiana vs Purdue, January 16, 2024, Mgbako's second foul, his chance of a third foul before halftime, and what his coach said after.
4. A season, team and player picker (2023-24 to 2025-26). It gives any player with 100 minutes or more his foul-rate group and that group's chance of a third foul before halftime.
5. The third foul rates by group, fitted on 2025 and tested on 2026, and the coach habit model next to the simple comparison.

The picker list comes from `web/data/roster.json`. The main build writes it. `.venv/bin/python -I twofouls/roster.py data/raw web/data/roster.json` writes it alone.

What the player number is and is not:

- It is his group's rate, not a rate of his own. There are three groups.
- It is the same at every clock time and score. The 2025 fit (1,382 starters) is too small to split each group by the clock. The page shows the rates by clock for all groups together.
- His group comes from his fouls per 40 minutes over the whole season picked. The fit used each player's other games only.
- The fitted rates run low. Starters who picked up a third foul in under 60 seconds on the floor are not counted.

## What the build reports

The build prints these and writes them to `web/data/model.json` (`third_foul` and `labels_2026`). `.venv/bin/python -I checks/numbers.py` recounts them from the event table.

Third foul before halftime, for starters who stayed on the floor 60 seconds or more after the second foul:

- Players are split into three groups by fouls per 40 minutes in their other games that season: low (up to 2.9), middle (up to 3.7), high (above 3.7). A player needs 100 minutes in other games.
- The groups and their rates are fitted on 2025 only. That is 1,382 starters from the 1,440 games in 2025 that have substitution rows. No earlier season has any. This is a small base.
- Tested on 2026, 6,070 starters the fit never saw. Predicted and actual: low 9.0% and 11.8%, middle 11.3% and 11.6%, high 16.9% and 20.2%.
- One rate for everyone (12.4%) misses a group's real rate by 3.4 in 100. The group's own rate misses by 2.2. Brier score 0.1256 against 0.1272.
- What it does not show: low and middle had the same real rate in 2026, so only the high group stands apart. All rates ran higher in 2026 (14.9% overall) than the 2025 fit expected.

The 2026 points effect of playing on, on the same 14,030 second fouls, with two ways of telling who played on:

- The no-lineup rule (named in a play before halftime), which is all that 2015 to 2024 have: -0.57 points (-1.33 to +0.18).
- Real on-floor seconds (60 or more): -0.43 points (-1.18 to +0.32).
- On-floor minus rule: +0.13 (-0.08 to +0.37). The ranges overlap and neither is clear of zero, so the label does not change the answer in 2026.
- The rule is wrong on some players. It calls 7,883 sat, and 819 of them were on the floor 60 seconds or more (2,384 for any time at all). It calls 6,147 played, and 907 of them were on for less than 60 seconds.

## What is not built

- The team's loss with the backup on the floor. It needs five-man lineups. The page says so under Methods and limits.
- A foul rate for one player with two fouls. The page gives his group's rate.
- A points number that moves with the clock or the score. The data cannot tell whether the effect changes as the half runs out.
- The site is not deployed.

## Limits

- Substitution records exist only for part of 2025 and all of 2026. For earlier seasons a starter counts as played if he is named in any play between his second foul and halftime.
- Men's games only. First half only.
