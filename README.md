# Two Fouls

Most starters with two fouls sit just before halftime. Almost all are back just after it. Here is what the data can and cannot say about that.

Live page: https://anudeepb.tech/hackathon/aqx

![The board one minute before halftime: 23 of 100 lamps lit, 77 dark and in the bench tray](docs/media/page.png)

It is for men's college basketball coaches. Pick a team, a player and the clock, and it gives the chance he picks up a third foul before halftime if he plays on.

## Quick start

No key and no data download. The numbers the page shows are already in `web/data`. You need [uv](https://docs.astral.sh/uv/) and Node 20 or newer.

```sh
uv venv .venv
uv pip install --python .venv/bin/python pandas pyarrow numpy pytest
.venv/bin/python -I -m pytest -q tests
cd web
npm ci
npx next build
```

The page is then in `web/out`. To look at it: `npx next dev` in `web`, then http://localhost:3000.

## Where the work is

- [`twofouls/core.py`](twofouls/core.py): finds each starter's second foul in the play-by-play (`second_foul_events`), rebuilds who was on the floor from substitution rows (`add_on_floor`), compares coaches by how often they played two-foul starters in their other games (`add_habit`, then `iv_effect`, and `iv_from_moments` for the 4,000 redraws), and fits the third foul chance by foul-rate group and clock (`third_foul_clock_fit`).
- [`twofouls/build.py`](twofouls/build.py): runs all of it on 11 seasons with pandas and numpy and writes `web/data/model.json`.
- [`checks/`](checks): the checks that recount the numbers and click through the page.
- [`web/app/page.tsx`](web/app/page.tsx): the page, a static Next.js site. The falling lamps are matter-js bodies in [`web/app/scene.ts`](web/app/scene.ts). It has no server, no key and no login.

## Rebuild every number from the raw data

- `sh scripts/fetch.sh` downloads men's college basketball play-by-play and box scores (ESPN data, sportsdataverse release files) for 11 seasons, 2015 to 2026 without 2021. About 800 MB.
- `.venv/bin/python -I spike/spike.py data/raw` checks that fouls name the player, that a starter's second foul can be timed, and that substitution records exist.
- `sh scripts/fetch.sh 2027` adds the season being played now. Only the picker reads it.
- `.venv/bin/python -I twofouls/build.py data/raw web/data/model.json` builds every number the site shows.

## What the page shows

1. The bench board: the share of two-foul starters on the floor in each minute of the game. Step the clock past halftime and it jumps from 23% to 95%. The headline states the jump.
2. One sentence on points: what playing a two-foul starter on is worth by halftime, 2015 to 2025, with its range and one call word. Today the call is "Too close to call". Next to it, how far the model misses the halftime margin on 2026, with and without the play-on term.
3. One real moment: Indiana vs Purdue, January 16, 2024, Mgbako's second foul, his chance of a third foul before halftime, and what his coach said after.
4. A season, team, player and clock picker (2023-24 to 2026-27, newest first). The 2026-27 minutes run through December 23, 2026. The rates are still fitted on 2024-25 and checked on 2025-26. It names the players on the team with under 100 minutes and says they do not have enough for a number. It gives any other player his foul-rate group and the chance of a third foul before halftime for that group and that part of the half. The clock has three bands: more than 10 minutes left, 5 to 10, under 5.
5. The third foul rates by group and clock, fitted on 2025, each with the real 2026 figure under it, and the coach habit model next to the simple comparison.
6. One count, not a result: in 2025-26, 4,356 starters with a foul rate sat out the rest of the half (under 60 seconds on the floor) after a second foul with under 5 minutes left. Among starters in the same groups who stayed on then, the real rate of a third foul was under 10 in 100 (4.5, 6.6 and 9.9). It does not say what playing them would have done. No coach has used the page yet.

The picker list comes from `web/data/roster.json`. The main build writes it. `.venv/bin/python -I twofouls/roster.py data/raw web/data/roster.json` writes it alone.

What the player number is and is not:

- It is the rate for his group and clock band, not a rate of his own. There are three groups and three clock bands.
- It does not move with the score.
- It is for starters who were on the floor at all between the second foul and halftime. It is not the chance for a starter who sits.
- Short stays count whether or not they ended in a foul. About 3 in 10 of these starters came out in under 60 seconds, so a starter left in for the rest of the half has longer to foul than this number allows for.
- His group comes from his fouls per 40 minutes over the whole season picked. The fit used each player's other games only.

## What the build reports

The build prints these and writes them to `web/data/model.json` (`third_foul`, `third_foul_clock` and `labels_2026`). `.venv/bin/python -I checks/numbers.py` recounts `third_foul` and `labels_2026` from the event table.

Third foul before halftime by foul-rate group and clock (`third_foul_clock`). This is the number on the page:

- Every starter with clean substitution records who was on the floor at all between his second foul and halftime. The rule looks at floor time only, never at whether he fouled.
- Fitted on 2025: 2,002 starters, 620 of them on for under 60 seconds. A logistic fit with one term for the group and one for the clock band, so the nine figures are not nine separate counts.
- Tested on 2026: 8,550 starters the fit did not use, 2,480 of them on for under 60 seconds.

| Foul-rate group | More than 10 minutes left | 5 to 10 | Under 5 |
|---|---|---|---|
| Low, fitted / 2026 | 13.8% / 17.4% | 9.8% / 11.8% | 5.4% / 4.5% |
| Middle, fitted / 2026 | 16.6% / 17.4% | 11.9% / 12.1% | 6.6% / 6.6% |
| High, fitted / 2026 | 23.3% / 25.3% | 17.2% / 19.8% | 9.7% / 9.9% |

- One rate for everyone (12.4%) misses a cell's real 2026 rate by 5.6 in 100. His group's rate alone misses by 5.1. Group and clock together miss by 1.3. Brier score 0.1197, 0.1183 and 0.1154.
- What it does not show: 2026 ran higher than the fit in 7 of the 9 cells. The low group with more than 10 minutes left is missed by 3.6 in 100.

The same test by group alone (`third_foul`), for starters who were on the floor 60 seconds or more after the second foul. These are not the rates on the page:

- Players are split into three groups by fouls per 40 minutes in their other games that season: low (up to 2.9), middle (up to 3.7), high (above 3.7). A player needs 100 minutes in other games.
- The groups and their rates are fitted on 2025 only. That is 1,382 starters from the 1,440 games in 2025 with substitution rows and a two-foul starter. No earlier season has any. This is a small base.
- Tested on 2026, 6,070 starters the fit did not use. Predicted and actual: low 9.0% and 11.8%, middle 11.3% and 11.6%, high 16.9% and 20.2%.
- One rate for everyone (12.4%) misses a group's real rate by 3.4 in 100. The group's own rate misses by 2.2. Brier score 0.1256 against 0.1272.
- What it does not show: low and middle had the same real rate in 2026, so only the high group stands apart. All rates ran higher in 2026 (14.9% overall) than the 2025 fit expected.

The 2026 points effect of playing on, on the same 13,932 second fouls, with two ways of telling who played on:

- The no-lineup rule (named in a play before halftime), which is all that 2015 to 2024 have: -0.46 points (-1.21 to +0.29).
- Real on-floor seconds (60 or more): -0.27 points (-1.02 to +0.46).
- On-floor minus rule: +0.18 (-0.02 to +0.41). The ranges overlap and neither is clear of zero, so the label does not change the answer in 2026.
- The rule is wrong on some players. It calls 7,852 sat, and 813 of them were on the floor 60 seconds or more (2,370 for any time at all). It calls 6,080 played, and 900 of them were on for less than 60 seconds.

The points effect of playing on, 2015 to 2025 (`model.all`):

- A coach's habit is how often his team played two-foul starters on in its other games that season. Every second foul from the game itself is left out, and the team needs five other games with one.
- Simple comparison: -1.0 points by halftime (-1.1 to -1.0). Coach habit model: 0.0 (-0.2 to +0.3), over 134,075 second fouls and 3,565 team-seasons. The range reaches zero, so the call is "Too close to call".
- The same model pointed at the margin before the foul, which playing on cannot cause: +0.2 (-0.2 to +0.5).
- An earlier build left out only the row's own second foul, so teammates from the same game stayed in the habit. That build gave -0.2 (-0.5 to 0.0).

## What is not built

- The team's loss with the backup on the floor. It needs five-man lineups. The page says so under Methods and limits.
- A foul rate for one player with two fouls. The page gives his group's rate.
- A points number that moves with the clock or the score. The data cannot tell whether the effect changes as the half runs out.

## Limits

- Substitution records exist only for part of 2025 and all of 2026. For earlier seasons a starter counts as played if he is named in any play between his second foul and halftime.
- Men's games only. First half only.

## Licence

The code is under the MIT licence, see [LICENSE](LICENSE). The data is ESPN's, taken from the [sportsdataverse-data](https://github.com/sportsdataverse/sportsdataverse-data) release files, which GitHub lists as CC BY 4.0. No raw data is in this repo.
