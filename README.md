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

1. The share of two-foul starters on the floor in each minute of the game, with the jump at halftime.
2. One real moment: Indiana vs Purdue, January 16, 2024, with sit and play as expected halftime margin, each with a range.
3. The coach habit model next to the simple comparison, and the result of the same check run on the 2026 season alone.

## What is not built

- The team's loss with the backup on the floor. It needs five-man lineups.
- A per-player foul rate with two fouls.
- A team and player picker. The page has one game, with sliders for clock and score.
- The site is not deployed.

## Limits

- Substitution records exist only for part of 2025 and all of 2026. For earlier seasons a starter counts as played if he is named in any play between his second foul and halftime.
- Men's games only. First half only.
