"""core: the trained model is scored on a season it never saw, on the margin to halftime.

Run from the repo root: .venv/bin/python -I checks/core.py
Rebuilds from data/raw, then reads the fresh file and the committed web/data/model.json.
Exits 0 only when the goal is met. Prints one line.
"""
import json, math, os, subprocess, sys, tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(ROOT)


def stop(expected, saw):
    print(f"FAIL core: expected {expected}; saw {saw}")
    sys.exit(1)


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


if not os.path.exists("data/raw/play_by_play_2026.parquet"):
    stop("the season files in data/raw (sh scripts/fetch.sh)", "no data/raw/play_by_play_2026.parquet")

tmp = tempfile.mkdtemp()
fresh_path = os.path.join(tmp, "model.json")
run = subprocess.run([sys.executable, "-I", "twofouls/build.py", "data/raw", fresh_path], capture_output=True, text=True)
if run.returncode != 0 or not os.path.exists(fresh_path):
    stop("twofouls/build.py to finish", (run.stderr or run.stdout).strip().splitlines()[-1:] or "no output")
m = json.load(open(fresh_path))
model = m.get("model") or {}

# 1. The outcome is the margin change from the second foul to halftime.
if model.get("outcome") != "halftime":
    stop('model.outcome == "halftime" (margin change from the second foul to halftime)', f"model.outcome = {model.get('outcome')!r}")

# 2. A real holdout: coefficients fitted without 2026, applied to 2026 rows, against a baseline.
h = m.get("holdout")
if not isinstance(h, dict):
    stop("a holdout block: 2015 to 2025 coefficients applied to 2026 rows, with rmse_model, rmse_baseline and calibration", f"top-level keys {sorted(m)}")
season = h.get("season")
fit_seasons = h.get("fit_seasons") or []
if season != 2026 or season in fit_seasons or len(fit_seasons) < 5:
    stop("holdout.season 2026 and holdout.fit_seasons without it", f"season {season}, fit_seasons {fit_seasons}")
if h.get("coef") != model.get("all", {}).get("coef") or not h.get("coef"):
    stop("holdout.coef to be the trained model.all.coef, not a refit", f"holdout.coef {h.get('coef')} vs model.all.coef {model.get('all', {}).get('coef')}")
for k in ("rmse_model", "rmse_baseline", "n"):
    if not num(h.get(k)) or h[k] <= 0:
        stop(f"holdout.{k} as a positive number", repr(h.get(k)))
cal = h.get("calibration") or []
if len(cal) != 5 or any(not (num(c.get("predicted")) and num(c.get("actual")) and num(c.get("n"))) for c in cal):
    stop("holdout.calibration with five groups of predicted, actual and n", f"{len(cal)} groups")
if sum(c["n"] for c in cal) != h["n"]:
    stop("calibration group sizes to add up to holdout.n", f"{sum(c['n'] for c in cal)} vs {h['n']}")

# 3. Check the actual side against the event table the build just wrote.
import pandas as pd
ev = pd.read_parquet("data/events.parquet")
rows = ev[(ev.season == 2026)].dropna(subset=["habit", "strength_gap", "margin_at_half", "margin_at_foul"])
truth = float((rows.margin_at_half - rows.margin_at_foul).mean())
said = sum(c["actual"] * c["n"] for c in cal) / h["n"]
if abs(len(rows) - h["n"]) > 0.02 * len(rows):
    stop(f"holdout.n near the {len(rows)} usable 2026 rows in data/events.parquet", h["n"])
if abs(truth - said) > 0.05:
    stop(f"calibration actuals to average {truth:.3f}, the 2026 mean margin change to halftime", f"{said:.3f}")

# 4. The effect per clock band, and whether it shrinks as time runs out.
bands = {(b.get("min_secs"), b.get("max_secs")): b for b in model.get("buckets") or []}
early, late = bands.get((600, 1201)), bands.get((0, 300))
if not early or not late or not all(num(b.get(k)) for b in (early, late) for k in ("effect", "lo", "hi")):
    stop("model.buckets with effect, lo, hi for the over 10 and under 5 minute bands", sorted(bands))
shrinks = (late["lo"] <= 0 <= late["hi"]) or abs(late["effect"]) < 0.5 * abs(early["effect"])
if model.get("priced") is not shrinks:
    stop(f"model.priced == {shrinks} (under 5 band includes zero, or is under half the over 10 band)", f"model.priced = {model.get('priced')!r}, under 5: {late['effect']:.2f} ({late['lo']:.2f} to {late['hi']:.2f}), over 10: {early['effect']:.2f}")

# 5. The page reads the committed file, so it must be this build.
try:
    c = json.load(open("web/data/model.json"))
    same = c.get("holdout", {}).get("coef") == h["coef"] and abs(c["holdout"]["rmse_model"] - h["rmse_model"]) < 0.005
except Exception as e:
    same, c = False, {"error": str(e)}
if not same:
    stop("web/data/model.json to hold the same holdout as a fresh build", "a different or older file")

print(f"ok core: 2026 holdout n={h['n']}, rmse model {h['rmse_model']:.2f} vs baseline {h['rmse_baseline']:.2f}; "
      f"play-on effect to halftime over 10 min {early['effect']:.2f}, under 5 min {late['effect']:.2f} ({late['lo']:.2f} to {late['hi']:.2f}); priced={shrinks}")
