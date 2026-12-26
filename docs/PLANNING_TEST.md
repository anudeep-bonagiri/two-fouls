# The planning number: what is tested, on what, and the pass mark

Written on December 26, 2026, before the 2026-27 season was scored. The commit that adds this file has no result in it. The result goes in below, whatever it is.

## Why

The page gives a chance of a third foul for so many more minutes. The rates were fitted on 2024-25. In 2025-26 the real chance was above the fitted one at all 15 points in the table. A coach who trusts the fitted number takes more risk than he picked.

One likely reason: ESPN's files have substitution records for 2024-25 only from February 11 on. In 2025-26, two-foul starters fouled faster through December 23 (2.15 third fouls per 40 minutes on the floor) than from January on (1.94). From February 11 on in 2025-26, the fitted rates expected 272.8 third fouls and 272 happened.

## The change

Every fitted rate is raised by one share, the same for all three foul-rate groups. The share is learned on 2025-26 games through December 23, 2025: 3,340 starters, 505 third fouls. It is the share that brings the average gap over the 15 points to zero. It came out at 18.2%.

I picked those weeks for two reasons. They are the same weeks of the season as the test. They also need the largest raise (8% was enough for the games after December 23), so the number leans to the careful side later in the season.

A foul-rate group for those games uses only games through December 23, 2025. That is how the page sees a season still being played.

| | Fitted, 1 in 5 after | Planned, 1 in 5 after |
|---|---|---|
| Low foul-rate group | 7.1 minutes | 6.0 minutes |
| Middle | 5.5 minutes | 4.6 minutes |
| High | 3.2 minutes | 2.7 minutes |

## The test

Season 2026-27 through December 23, 2026: 2,748 games in the play-by-play file, all with substitution rows. The file was already on disk for the player picker. Before writing this I looked at its game count, its dates and whether it has substitution rows. I did not count a foul in it.

File checked: `play_by_play_2027.parquet`, sha256 `881afbac6a399462d01c81213b83bfe0872a8d74084b3bee7e30d9abfec75c5e`.

It is run once, with `.venv/bin/python -I twofouls/planning.py test`. The script refuses a second run.

## The pass mark

All three must hold. The real share is the Kaplan-Meier curve over minutes on the floor, as before.

1. The average gap, real minus planned, over 15 points (three groups, five lengths of time, groups weighted by size) is between -2 and +2 in 100.
2. The average miss of the planned numbers is smaller than the average miss of the fitted numbers on the same starters.
3. The check a coach needs. Give each group the minutes the plan allows at a 20 in 100 risk. By then no more than 22 in 100 really have a third foul, all groups together.

How hard is it? I redrew the 2025-26 weeks 400 times. A right correction passes all three about 84 times in 100. The old numbers would pass the first about 7 times in 100.

I will also report the count of points where the real share is above the planned one, and the same check at 10, 15, 25 and 30 in 100. They carry no mark.

If it fails, the page keeps the fitted numbers and this file says so.

## What it does not show

- The test covers November and December only. Later months of 2026-27 have not been played. Last season they ran lower than these weeks.
- It is one more season, not many. Only three seasons have substitution records.
- Every starter counted here was sent back in by his coach. A player his coach kept on the bench may foul faster.

## Result

Run once on December 26, 2026, on commit a9a3801. It passed all three marks. 3,627 starters, 582 third fouls, from the 2,547 games with a two-foul starter.

| Mark | Planned | Fitted, for comparison | Needed |
|---|---|---|---|
| Average gap, real minus the number | +0.9 in 100 | +4.4 in 100 | -2 to +2 |
| Average miss | 3.4 in 100 | 4.6 in 100 | smaller than the fitted one |
| Really had a third foul at the 20 in 100 minutes | 21.6 in 100 | | 22 or less |

No mark on these: the real share was above the plan at 8 of 15 points, and above the fitted number at 14 of 15. The other risks came out at 10.7 for 10, 16.0 for 15, 28.3 for 25 and 33.4 for 30.

Where it is weak: the low foul-rate group. At its 6.0 minutes 25.3 in 100 had a third foul (90% range 21.8 to 28.7), not 20. The middle group came out at 20.3 and the high group at 19.7. The plan was not changed after seeing this. The page prints the 2026-27 figure beside every answer, and says to lean shorter when it ran over the risk picked.

`checks/numbers.py` recounts this result with its own code.
