# Two Fouls

Your starter has two fouls. How many more minutes can he play before halftime, at the risk you pick?

Live page: https://anudeepb.tech/hackathon/aqx

![The first screen: Mackenzie Mgbako has two fouls. Give him up to 4:30 more before halftime. 31 lamps for the 15:30 left, 9 lit.](docs/media/answer.png)

It is for men's college basketball coaches. Pick a player, the time left and the risk of a third foul you accept. The page gives him a number of minutes, then what sitting gave up in 2025-26.

- **The minutes held up on a season they had not seen.** The pass mark was [written down first](docs/PLANNING_TEST.md). At a 20 in 100 risk, 21.6 in 100 of 3,627 starters in 2026-27 really had a third foul by then.
- **Sitting costs minutes and saves few foul-outs.** With more than 10 minutes left, starters who sat to halftime played 3.6 fewer minutes than those who came back in. They fouled out 13 times in 100, against 14. Coaches chose who sat, so this is a count, not proof.
- **It is common.** In 2025-26, 5,039 starters with a minute or more left never came back before halftime. At 20 in 100, 1,854 of them could have played every second left.

Most coaches sit him anyway, until the horn:

![Two boards of 100 lamps. One minute before halftime 75 in 100 two-foul starters sit. When the second half starts, 4 do.](docs/media/halftime.png)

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

- [`twofouls/core.py`](twofouls/core.py): finds each starter's second foul in the play-by-play (`second_foul_events`), rebuilds who was on the floor from substitution rows (`add_on_floor`), compares coaches by how often they played two-foul starters in their other games (`add_habit`, then `iv_effect`, and `iv_from_moments` for the 4,000 redraws), fits the third foul rate per minute on the floor for each foul-rate group (`third_foul_fit`), and scores it on the next season against a Kaplan-Meier curve (`third_foul_test`).
- [`twofouls/build.py`](twofouls/build.py): runs all of it on 11 seasons with pandas and numpy and writes `web/data/model.json`.
- [`twofouls/planning.py`](twofouls/planning.py): the minutes on the first screen. It learns how much to raise the fitted rates (`learn_raise`), scores them once on 2026-27 (`score`, `verdict`), and counts what sitting gave up (`sitting`) and how many could have stayed on (`prize`).
- [`checks/`](checks): the checks that recount the numbers and click through the page.
- [`web/app/page.tsx`](web/app/page.tsx): the page, a static Next.js site. The falling lamps are matter-js bodies in [`web/app/scene.ts`](web/app/scene.ts). It has no server, no key and no login.

## Rebuild every number from the raw data

- `sh scripts/fetch.sh` downloads men's college basketball play-by-play and box scores (ESPN data, sportsdataverse release files) for 11 seasons, 2015 to 2026 without 2021. About 800 MB.
- `.venv/bin/python -I spike/spike.py data/raw` checks that fouls name the player, that a starter's second foul can be timed, and that substitution records exist.
- `sh scripts/fetch.sh 2027` adds the season being played now. The picker reads it, and the planning number was tested on it.
- `.venv/bin/python -I twofouls/build.py data/raw web/data/model.json` builds the fitted rates, the board, the points and the picker.
- `.venv/bin/python -I twofouls/planning.py learn` builds the planning rates, what sitting gave up and the count of who could have stayed on. The test on 2026-27 is stored in `web/data/planning.json` and does not run twice.

## What the page shows

1. The answer: up to how many more minutes he can play before halftime. It takes a season (2023-24 to 2026-27), a team, a player, the time left and a risk of 10, 15, 20, 25 or 30 in 100. The minutes use the planning rates and are rounded down to the half minute. If the whole time left is under the risk, it says play him to halftime. The real 2026-27 figure for his group is printed beside it. Under it: what sitting gave up, how many starters could have stayed on at that risk, and the points call.
2. The bench board: the share of two-foul starters on the floor at each minute mark. At 1:00 left in the first half it is 25%. At the start of the second half it is 96%. Starters with fewer fouls, counted at the same marks in the same games, are at 75% and 96%.
3. One sentence on points: what playing a two-foul starter on is worth by halftime, 2015 to 2025, with its range and one call word. Today the call is "Too close to call". It is one answer for all starters, not for the player picked. Next to it, how far the model misses the halftime margin on 2026, with and without the play-on term.
4. One real moment: Indiana vs Purdue, January 16, 2024, Mgbako's second foul, his chance of a third foul before halftime, and what his coach said after.
5. The same question the other way round: pick the minutes he plays before halftime: 2, 4, 6, 8 or 10 more. The 2026-27 minutes run through December 23, 2026. The rates are still fitted on 2024-25 and checked on 2025-26. It gives the player his foul-rate group, the chance of a third foul for that many minutes, the planning number beside it, and how many minutes it takes that group to reach 1 in 5. It names the players on the team with under 100 minutes and says they do not have enough for a number.
6. The third foul chance by group and minutes, each with the planning number and the real 2025-26 and 2026-27 figures under it, and the coach habit model next to the simple comparison.

The count of 1,854 comes from the planning rates. By the lower fitted rates it is 2,203. Either way it does not say what playing them would have done to the score. No coach has used the page yet.

A new season keeps the same player, also when he changed teams. The pick is in the page address, so a reload or a shared link opens on it.

The picker list comes from `web/data/roster.json`. The main build writes it. `.venv/bin/python -I twofouls/roster.py data/raw web/data/roster.json` writes it alone.

What the player number is and is not:

- It is the rate for his group, not a rate of his own. There are three groups.
- It counts minutes on the floor, not minutes on the clock. Bench time adds nothing.
- It does not move with the score.
- It comes from starters whose coach let them play with two fouls. A player his coach would not trust may do worse.
- Few starters stay on long, so the 10 minute figures rest on few of them. By 10 minutes there were 55, 34 and 17 in 2025-26.
- His group comes from his fouls per 40 minutes over the whole season picked. The fit used each player's other games only. Early in a season it can still move: of the 3,422 players with 100 minutes by December 23, 2025, 24% ended that season in another group.

## What the build reports

The build prints these and writes them to `web/data/model.json`. `.venv/bin/python -I checks/numbers.py` recounts `third_foul`, `sat` and `labels_2026` from the event table with its own code. Seasons are named by the year they end in: 2026 is 2025-26.

The planning number (`web/data/planning.json`), the minutes on the first screen:

- The fitted rates below read low. One likely reason: the 2024-25 files have substitution records only from February 11 on, and two-foul starters foul faster early in the season.
- So every rate is raised by one share, 18.2%, learned on 2025-26 games through December 23, 2025.
- Tested once on 2026-27 games through December 23, 2026: 3,627 starters. The real chance was 0.9 in 100 above the plan on average, and 4.4 above the fitted number. All three marks held.
- Weak spot: starters who rarely foul. At their 6.0 minutes 25 in 100 had a third foul, not 20.
- The test covers November and December only. After December 23 last season the rates ran lower, so the plan should be on the careful side then. That is not tested on a new season.

| Risk picked | Really had a third foul, 2026-27 | Low group | Middle group | High group |
|---|---|---|---|---|
| 10 in 100 | 10.7 | 2.8 min | 2.2 min | 1.3 min |
| 15 in 100 | 16.0 | 4.3 min | 3.4 min | 2.0 min |
| 20 in 100 | 21.6 | 6.0 min | 4.6 min | 2.7 min |
| 25 in 100 | 28.3 | 7.7 min | 6.0 min | 3.5 min |
| 30 in 100 | 33.4 | 9.5 min | 7.4 min | 4.3 min |

What sitting gave up (`sitting`), 2025-26, by time left at the second foul. Minutes are set against each starter's average in his other games:

| Left | Fewer minutes if he sat | Fouled out, sat | Fouled out, came back |
|---|---|---|---|
| More than 10 minutes | 3.6 (3.2 to 3.9) | 13 in 100 of 852 | 14 in 100 of 2,647 |
| 5 to 10 minutes | 2.1 (1.8 to 2.4) | 12 in 100 of 1,892 | 11 in 100 of 2,820 |
| 1 to 5 minutes | 1.5 (1.3 to 1.8) | 11 in 100 of 2,295 | 11 in 100 of 2,378 |

Third foul before halftime by foul-rate group and minutes on the floor (`third_foul`). This is the first fit, still on the page under the board:

- Every starter with clean substitution records who was on the floor at all between his second foul and halftime. The rule looks at floor time only, never at whether he fouled.
- Players are split into three groups by fouls per 40 minutes in their other games that season: low (up to 2.9), middle (up to 3.8), high (above 3.8). A player needs 100 minutes in other games.
- Each group gets one rate: third fouls per minute on the floor with two fouls, an exponential survival model. The chance after m minutes is 1 - exp(-rate x m). Time on the bench and time after the third foul do not count.
- Fitted on 2025 only: 2,002 starters, 248 third fouls, 5,365 minutes on the floor, from the 1,440 games in 2025 with substitution rows and a two-foul starter. No earlier season has any. This is a small base.
- Tested on 2026: 8,550 starters the fit did not use. The real figure is the Kaplan-Meier curve over minutes on the floor.

| He plays | Low, fitted / 2026 | Middle, fitted / 2026 | High, fitted / 2026 |
|---|---|---|---|
| 2 more minutes | 6.1% / 6.3% | 7.8% / 8.0% | 13.1% / 14.1% |
| 4 more minutes | 11.9% / 13.7% | 15.0% / 15.5% | 24.5% / 27.0% |
| 6 more minutes | 17.3% / 21.3% | 21.6% / 23.1% | 34.5% / 37.9% |
| 8 more minutes | 22.4% / 24.2% | 27.7% / 30.2% | 43.1% / 47.0% |
| 10 more minutes | 27.1% / 27.8% | 33.4% / 37.4% | 50.6% / 57.2% |
| 1 in 5 after | 7.1 minutes | 5.5 minutes | 3.2 minutes |

- On average over the table, his group's figure misses the real one by 2.3 in 100. One rate for everyone misses by 6.4.
- It read low: 2026 ran higher than the fit at all 15 points. That is why the first screen uses the planning number. By 10 minutes only 55, 34 and 17 starters were still on the floor.
- Starters who stayed on and starters who sat and came back foul at about the same rate: 2.08 third fouls per 40 minutes on the floor before he first came out, 1.95 after he came back.
- How late the second foul came matters little once minutes are counted: 1.9 third fouls per 40 minutes on the floor with more than 10 minutes left, 2.1 with 5 to 10, 2.2 with under 5.

The 2026 points effect of playing on, on the same 13,932 second fouls, with two ways of telling who played on:

- The no-lineup rule (named in a play before halftime), which is all that 2015 to 2024 have: -0.46 points (-1.21 to +0.29).
- Real on-floor seconds (60 or more): -0.27 points (-1.02 to +0.46).
- On-floor minus rule: +0.18 (-0.02 to +0.41). The ranges overlap and neither is clear of zero, so the label does not change the answer in 2026.
- The rule is wrong on some players. It calls 7,852 sat, and 813 of them were on the floor 60 seconds or more (2,370 for any time at all). It calls 6,080 played, and 900 of them were on for less than 60 seconds.

The points effect of playing on, 2015 to 2025 (`model.all`):

- A coach's habit is how often his team played two-foul starters on in its other games that season. Every second foul from the game itself is left out, and the team needs five other games with one.
- Simple comparison: -1.0 points by halftime (-1.1 to -1.0). Coach habit model: 0.0 (-0.2 to +0.3), over 134,075 second fouls and 3,565 team-seasons. The range reaches zero, so the call is "Too close to call".
- The same model pointed at the margin before the foul, which playing on cannot cause: +0.2 (-0.2 to +0.5).
- Run to the final score instead (`buzzer`), the same model says playing on costs 1.3 points (0.8 to 1.8). By the page's rule that would read "Sit". I do not use it. For second fouls in the last 2 minutes of the half, where there is almost no time left to play on, it still says 3.0 points (1.1 to 5.0), so it picks up something else about those teams. The same check to halftime gives -0.1 (-0.5 to +0.4).

## What is not built

- The team's loss with the backup on the floor. It needs five-man lineups. The page says so under Methods and limits.
- A foul rate for one player with two fouls. The page gives his group's rate.
- A points number that moves with the clock or the score. The data cannot tell whether the effect changes as the half runs out.

## Limits

- Substitution records exist only for part of 2025 and all of 2026. For earlier seasons a starter counts as played if he is named in any play between his second foul and halftime.
- The points stop at halftime. What a third foul costs in the second half is not priced.
- Men's games only. First half only.

## Who did this before

- Ken Pomeroy tracks how much coaches play two-foul starters. His 2020-21 figure, 23% of the minutes left in the half, is quoted by [Hoop Vision](https://hoopvision.substack.com/p/foul-trouble-and-the-auto-bench). The figure here is 25%.
- For the NBA the answers differ. [Maymin, Maymin and Shen](https://engineering.nyu.edu/news/rethinking-foul-trouble) found that coaches may be right to sit him. [Daniel Walco's 2018 dissertation](https://knowledge.uchicago.edu/records/430gm-j9h95) found the opposite: the team does better with him on the court.
- New here: a number of minutes at a risk the coach picks, tested on a season it had not seen, and a comparison of coaches over 11 college seasons.

## Licence

The code is under the MIT licence, see [LICENSE](LICENSE). The data is ESPN's, taken from the [sportsdataverse-data](https://github.com/sportsdataverse/sportsdataverse-data) release files, which GitHub lists as CC BY 4.0. No raw data is in this repo.
