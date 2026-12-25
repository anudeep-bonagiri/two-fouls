#!/bin/sh
# stranger: a fresh clone installs, tests and builds the page from the README alone, with no data download and no key.
# Run from the repo root: sh checks/stranger.sh
# Clones the last commit into a temporary folder, runs the README's quick start block there, then looks at the built page.
# Exits 0 only when the goal is met. Prints one line.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
stop() { echo "FAIL stranger: expected $1; saw $2"; exit 1; }

git clone -q "$ROOT" "$T/clone" 2>/dev/null || stop "the repo to clone" "git clone failed"
cd "$T/clone" || exit 1

# 1. The README has one quick start block a stranger can paste.
awk '/^## Quick start/{s=1;next} s&&/^```/{if(b){exit}b=1;next} s&&/^## /{exit} b{print}' README.md > "$T/quick.sh"
[ -s "$T/quick.sh" ] || stop 'a "## Quick start" section in README.md with one fenced block of commands' "none"
grep -Eq 'fetch\.sh|data/raw' "$T/quick.sh" && stop "a quick start that needs no data download" "it uses data/raw or fetch.sh"

# 2. Those commands run clean in the clone.
sh -e "$T/quick.sh" > "$T/quick.log" 2>&1 || stop "the README quick start to exit 0" "$(grep -v '^$' "$T/quick.log" | tail -1 | cut -c1-160)"
PASSED="$(grep -Eo '[0-9]+ passed' "$T/quick.log" | tail -1)"
[ -n "$PASSED" ] || stop "the quick start to run the tests" "no 'N passed' line"
grep -Eq '[0-9]+ (failed|error)' "$T/quick.log" && stop "no failing tests" "$(grep -E '[0-9]+ (failed|error)' "$T/quick.log" | tail -1)"

# 3. It built the page, and the page is the one in the demo.
PAGE="web/out/index.html"
[ -s "$PAGE" ] || stop "the quick start to build $PAGE" "no file"
grep -q 'data-testid="team"' "$PAGE" || stop "the built page to carry the team picker" "no picker in $PAGE"
grep -q 'data-testid="clock-strip"' "$PAGE" || stop "the built page to carry the bench board" "no clock strip in $PAGE"

# 4. One tagline everywhere: the README's first line under the title is the page's description.
TAG="$(awk 'NR>1&&NF{print;exit}' README.md)"
DESC="$(grep -o '<meta name="description" content="[^"]*"' "$PAGE" | head -1 | sed 's/.*content="//;s/"$//' | sed "s/&#x27;/'/g;s/&amp;/\&/g")"
[ "$TAG" = "$DESC" ] || stop "the README tagline to match the page description" "README: \"$TAG\" / page: \"$DESC\""
echo "$TAG" | grep -Eqi 'in points|backup' && stop "a tagline that promises only what is built" "\"$TAG\""
grep -Eqi 'not built yet|never saw' README.md "$PAGE" && stop 'no "not built yet" or "never saw" in the README or page' "still there"

echo "ok stranger: fresh clone ran the README quick start, $PASSED, built the page with the picker, tagline \"$TAG\""
