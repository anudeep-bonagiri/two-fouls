#!/bin/sh
# Download ESPN men's college basketball play-by-play and box scores (sportsdataverse release files).
# Usage: sh scripts/fetch.sh [seasons...]   Default: 2015-2020 and 2022-2026. About 800 MB. Add 2027 for the season being played now (picker only).
cd "$(dirname "$0")/.." && mkdir -p data/raw && cd data/raw
B=https://github.com/sportsdataverse/sportsdataverse-data/releases/download
for y in ${@:-2015 2016 2017 2018 2019 2020 2022 2023 2024 2025 2026}; do
  [ -s play_by_play_$y.parquet ] || curl -fsSL -o play_by_play_$y.parquet $B/espn_mens_college_basketball_pbp/play_by_play_$y.parquet
  [ -s player_box_$y.parquet ] || curl -fsSL -o player_box_$y.parquet $B/espn_mens_college_basketball_player_boxscores/player_box_$y.parquet
done
ls -1 | wc -l
