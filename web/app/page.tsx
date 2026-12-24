"use client";
import { Children, useRef, useState } from "react";
import model from "../data/model.json";
import BenchBoard, { type Minute } from "./BenchBoard";
import Chair, { type Pose } from "./Chair";

type Bucket = (typeof model.model.buckets)[number];
type Path = { v: number; lo: number; hi: number };

function pctile(a: number[], q: number) {
  const s = [...a].sort((x, y) => x - y);
  return s[Math.min(s.length - 1, Math.max(0, Math.round((q / 100) * (s.length - 1))))];
}

// Expected final margin for each path. Coefficients are [play effect, constant, strength, margin, share of half left].
function paths(b: Bucket, secsLeft: number, margin: number, gap: number) {
  const x = [1, (gap * (secsLeft + 1200)) / 2400, margin, secsLeft / 1200];
  const sitOf = (c: number[]) => margin + c[1] * x[0] + c[2] * x[1] + c[3] * x[2] + c[4] * x[3];
  const sits = b.draws.map(sitOf);
  const plays = b.draws.map((c, i) => sits[i] + c[0]);
  const sit = sitOf(b.coef);
  return {
    sit: { v: sit, lo: pctile(sits, 5), hi: pctile(sits, 95) },
    play: { v: sit + b.coef[0], lo: pctile(plays, 5), hi: pctile(plays, 95) },
  };
}

const pts = (v: number) => (v > 0 ? "+" : "") + v.toFixed(1);
const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const pc = (v: number) => `${Math.round(v * 100)}%`;
const num = (v: number) => v.toLocaleString("en-US");

// Every number on the page is set in lamp type.
// The font's own point and colon read as plus signs at small sizes, so those two are drawn as single lamps.
const lamps = (t: string) => t.split(/([.:])/).map((x, i) => (x === "." ? <span key={i} className="pt">.</span> : x === ":" ? <span key={i} className="pt co">:</span> : x));
const N = ({ children, className = "n" }: { children: React.ReactNode; className?: string }) => (
  <span className={className}>{Children.map(children, (ch) => (typeof ch === "string" || typeof ch === "number" ? lamps(String(ch)) : ch))}</span>
);
const Rng = ({ lo, hi }: { lo: number; hi: number }) => <span style={{ whiteSpace: "nowrap" }}><N>{pts(lo)}</N><span className="to"> to </span><N>{pts(hi)}</N></span>;

function PathBars({ sit, play }: { sit: Path; play: Path }) {
  const lo = Math.floor(Math.min(sit.lo, play.lo, 0) - 1);
  const hi = Math.ceil(Math.max(sit.hi, play.hi, 0) + 1);
  const X = (v: number) => ((v - lo) / (hi - lo)) * 100;
  const row = (label: string, p: Path, cls: string) => (
    <div>
      <div className="barhead">
        <span className="cap">{label}</span>
        <N>{pts(p.v)}</N>
        <span className="range"><Rng lo={p.lo} hi={p.hi} /></span>
      </div>
      <div className="track">
        <i className="zero" style={{ left: `${X(0)}%` }} />
        <i className={`bar ${cls}`} style={{ left: `${Math.min(X(0), X(p.v))}%`, width: `${Math.abs(X(p.v) - X(0))}%` }} />
        <i className="whisk" style={{ left: `${X(p.lo)}%`, width: `${X(p.hi) - X(p.lo)}%` }} />
      </div>
    </div>
  );
  return (
    <div className="bars" role="img" aria-label={`Expected final margin. Sit: ${pts(sit.v)}, range ${pts(sit.lo)} to ${pts(sit.hi)}. Play: ${pts(play.v)}, range ${pts(play.lo)} to ${pts(play.hi)}.`}>
      {row("Sit", sit, "sit")}
      {row("Play", play, "play")}
      <div className="axis"><span style={{ left: `${X(0)}%`, transform: X(0) > 85 ? "translateX(-100%)" : X(0) < 15 ? "none" : undefined }}>tie game</span></div>
    </div>
  );
}

function Strip({ label, min, max, step, value, onChange, text }: { label: string; min: number; max: number; step: number; value: number; onChange: (v: number) => void; text: string }) {
  return (
    <label>
      <span className="cap">{label}</span><N>{text}</N>
      <span className="strip slim" style={{ display: "block" }}>
        <span className="ticks" />
        <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} aria-valuetext={text} />
      </span>
    </label>
  );
}

export default function Page() {
  const c = model.card!;
  const of = model.on_floor;
  const all = model.model.all;
  const bt = model.backtest;
  const train = model.model.train_seasons;
  const minutes = of.chart.filter((r) => r.share !== null) as Minute[];

  const [minute, setMinute] = useState(19);
  const [secs, setSecs] = useState(c.secs_left_in_half);
  const [margin, setMargin] = useState(c.margin_at_foul);
  const methods = useRef<HTMLDetailsElement>(null);

  const b = model.model.buckets.find((x) => secs >= x.min_secs && secs < x.max_secs)!;
  const p = paths(b, secs, margin, c.strength_gap);
  const verdict = b.hi < 0 ? "Sit him" : b.lo > 0 ? "Play him" : "Too close to call";
  const pose: Pose = b.hi < 0 ? "sit" : b.lo > 0 ? "play" : "close";
  const isCard = secs === c.secs_left_in_half && margin === c.margin_at_foul;
  const last = c.player.split(" ").pop();
  const score = margin === 0 ? "tied" : margin > 0 ? `up ${margin}` : `down ${-margin}`;
  const day = new Date(`${c.date}T12:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });

  return (
    <main>
      <section className="first wrap">
        <div className="lede">
          <h1><span>We tried to</span> <span>prove the two-foul</span> <span>bench wrong<span className="pt">.</span></span></h1>
          <p className="sub">
            Across <N>{num(all.n)}</N> two-foul moments from <N>{train[0]}</N> to <N>{train[train.length - 1]}</N>, playing on was worth <N>{pts(all.effect)}</N> points by the final buzzer (<Rng lo={all.lo} hi={all.hi} />). On the <N>{bt.season}</N> season the model never saw: <N>{pts(bt.model.all.effect)}</N> (<Rng lo={bt.model.all.lo} hi={bt.model.all.hi} />). Sitting him looks about right, or no different.
          </p>
          <div className="chair-left"><Chair pose={minute < 20 ? "sit" : "shut"} size={104} /></div>
        </div>
        <BenchBoard data={minutes} m={minute} onMinute={setMinute} onMethods={() => { if (methods.current) methods.current.open = true; }} />
      </section>

      <div className="below wrap">
        <section className="band" id="game">
          <div className="statrow" aria-label={`${c.player}, ${2} fouls, ${clock(secs)} left in the first half, ${score}`}>
            <div><span className="cap">Plyr</span><N>{last}</N></div>
            <div><span className="cap">Fls</span><N>2</N></div>
            <div><span className="cap">1st half</span><N>{clock(secs)}</N></div>
            <div><span className="cap">{margin === 0 ? "Tied" : margin > 0 ? "Up" : "Down"}</span><N>{Math.abs(margin)}</N></div>
          </div>
          <div className="narrow">
            <h2>{c.team} vs {c.opponent}, {day}</h2>
            <p>
              {c.player} picks up his second foul with <N>{clock(c.secs_left_in_half)}</N> left in the first half. {c.team} trails by <N>{-c.margin_at_foul}</N>. Expected final margin for {c.team}, each way:
            </p>
            <PathBars sit={p.sit} play={p.play} />
            <div className="verdict">
              <Chair pose={pose} size={72} />
              <p>
                <span className="call">{verdict}</span>
                Playing him on is worth <N>{pts(b.coef[0])}</N> points (<Rng lo={b.lo} hi={b.hi} />) by the final buzzer.
              </p>
            </div>
            <p className="small">
              On the <N>{bt.season}</N> season the model never saw, the same number for all moments is <N>{pts(bt.model.all.effect)}</N> (<Rng lo={bt.model.all.lo} hi={bt.model.all.hi} />). That range includes zero. Read the call as about right, or no different.
            </p>
            <div className="controls">
              <Strip label="Time left in the half" min={30} max={1170} step={30} value={secs} onChange={setSecs} text={clock(secs)} />
              <Strip label="Score" min={-20} max={20} step={1} value={margin} onChange={setMargin} text={score} />
            </div>
            {!isCard && (
              <p className="small">
                You moved the clock or score. This is no longer the real game moment.{" "}
                <button className="reset" onClick={() => { setSecs(c.secs_left_in_half); setMargin(c.margin_at_foul); }}>Back to the real moment</button>
              </p>
            )}
            <details>
              <summary>How to read the bars and the call</summary>
              <div className="small">
                <p>The call uses the range on the gap between the two bars. If that range includes zero the tool says too close to call. Ranges are 90% ranges for the average outcome in this spot, not for one game. This estimate is for games with {b.label}, from <N>{num(b.n)}</N> two-foul starters.</p>
              </div>
            </details>
          </div>
        </section>

        <section className="band">
          <div className="narrow">
            <h2>What his coach said</h2>
            <blockquote>&ldquo;I probably should have played, not Ware, but Mac (Mgbako) a little more even with the two fouls, but I elected not to do that.&rdquo;</blockquote>
            <p className="by">
              Mike Woodson, {c.team} coach, after the game.{" "}
              <a href="https://www.thedailyhoosier.com/woodson-acknowledges-he-should-have-played-mackenzie-mgbako-with-two-fouls" target="_blank" rel="noopener noreferrer">The Daily Hoosier</a>
            </p>
          </div>
          <h3 style={{ marginTop: 22 }}>What happened</h3>
          <div className="statrow">
            <div><span className="cap">At the foul</span><N>{c.margin_at_foul}</N></div>
            <div><span className="cap">At the half</span><N>{c.margin_at_half}</N></div>
            <div><span className="cap">Final</span><N>{c.final_margin}</N></div>
            <div><span className="cap">His fouls</span><N>{c.final_fouls}</N></div>
          </div>
          <div className="narrow">
            <p>
              He sat until halftime. {c.team} went from down <N>{-c.margin_at_foul}</N> to down <N>{-c.margin_at_half}</N> at the half and lost by <N>{-c.final_margin}</N>. He finished the game with <N>{c.final_fouls}</N> fouls.
            </p>
            <details>
              <summary>One game is one game</summary>
              <div className="small">
                <p>The model says that across <N>{num(model.events_in_model)}</N> such moments, teams whose coaches usually play on did slightly worse than teams whose coaches usually sit. That season {c.team} played a two-foul starter on before halftime in <N>{c.team_played_on}</N> of <N>{c.team_events}</N> cases. There are no substitution records for <N>2024</N>, so sat here means he was not named in any play between the foul and halftime.</p>
              </div>
            </details>
          </div>
        </section>

        <section className="band">
          <div className="cols">
            <div>
              <h2>How often does he foul once he has two?</h2>
              <div className="statrow three">
                <div><span className="cap">With two</span><N>{of.fouls_per_40_with_two.toFixed(1)}</N><span className="unit">starters who stayed on, before halftime</span></div>
                <div><span className="cap">Season</span><N>{of.fouls_per_40_season.toFixed(1)}</N><span className="unit">the same players, all minutes</span></div>
                <div><span className="cap">{last}</span><N>{c.season_fouls_per_40.toFixed(1)}</N><span className="unit">his season, all minutes</span></div>
              </div>
              <p className="small">Fouls per <N>40</N> minutes. A per-player rate with two fouls is not built yet.</p>
              <h3>Third foul before halftime, for those who played on</h3>
              <ul className="list">
                {of.third_foul_if_played.map((t) => (
                  <li key={t.label}><N>{pc(t.third_before_half)}</N><span>{t.label} (<N>{num(t.n)}</N> players)</span></li>
                ))}
              </ul>
            </div>
            <div>
              <h2>How much does the team lose with his backup on?</h2>
              <p>Not built yet. It needs the full five players on the floor for each team, and that is the next build step.</p>
              <p className="small">So the bars above do not yet know this player or his backup. They know the clock, the score, the two teams and how coaches like his have fared. The size of the effect is not proven: on <N>{bt.season}</N> the range includes zero.</p>
            </div>
          </div>
        </section>

        <section className="band">
          <h2>Points from playing on: the simple count and the corrected one</h2>
          <div className="pair narrow">
            <div><span className="cap">Simple comparison (biased)</span><N>{pts(all.naive)}</N><span className="small"><Rng lo={all.naive_lo} hi={all.naive_hi} /></span></div>
            <div><span className="cap">Coach habit model</span><N>{pts(all.effect)}</N><span className="small"><Rng lo={all.lo} hi={all.hi} /></span></div>
          </div>
          <div className="narrow">
            <p>Coaches choose who to trust with two fouls, so comparing players who sat with players who played is biased. This model compares coaches instead: how often a coach played two-foul starters on in his other games that season.</p>
            <table>
              <thead>
                <tr><th className="cap">Points from playing on</th><th className="cap">Coach habit model</th><th className="cap">Simple (biased)</th></tr>
              </thead>
              <tbody>
                {model.model.buckets.map((x) => (
                  <tr key={x.label}>
                    <td>{x.label}</td>
                    <td><N>{pts(x.coef[0])}</N><span className="rng"><Rng lo={x.lo} hi={x.hi} /></span></td>
                    <td><N>{pts(x.naive)}</N><span className="rng"><Rng lo={x.naive_lo} hi={x.naive_hi} /></span></td>
                  </tr>
                ))}
                <tr className="sum">
                  <td>All, seasons {train[0]} to {train[train.length - 1]}</td>
                  <td><N>{pts(all.effect)}</N><span className="rng"><Rng lo={all.lo} hi={all.hi} /></span></td>
                  <td><N>{pts(all.naive)}</N><span className="rng"><Rng lo={all.naive_lo} hi={all.naive_hi} /></span></td>
                </tr>
                <tr>
                  <td>Season the model never saw ({bt.season})</td>
                  <td><N>{pts(bt.model.all.effect)}</N><span className="rng"><Rng lo={bt.model.all.lo} hi={bt.model.all.hi} /></span></td>
                  <td><N>{pts(bt.model.all.naive)}</N><span className="rng"><Rng lo={bt.model.all.naive_lo} hi={bt.model.all.naive_hi} /></span></td>
                </tr>
              </tbody>
            </table>
            <p>
              In <N>{bt.season}</N>, <N>{num(bt.benched)}</N> starters were benched until halftime after a second foul. <N>{num(bt.benched_three_or_fewer)}</N> of them (<N>{pc(bt.benched_three_or_fewer / bt.benched)}</N>) finished with three fouls or fewer, and <N>{num(bt.benched_fouled_out)}</N> (<N>{pc(bt.benched_fouled_out / bt.benched)}</N>) fouled out. Of the <N>{num(bt.played_on)}</N> who played on, <N>{num(bt.played_on_fouled_out)}</N> (<N>{pc(bt.played_on_fouled_out / bt.played_on)}</N>) fouled out.
            </p>
            <details id="methods" ref={methods}>
              <summary>Methods and limits</summary>
              <div className="small">
                <p>Check on the method: the same model pointed at the margin before the foul, which playing on cannot cause, gives <N>{pts(model.model.placebo.effect)}</N> (<Rng lo={model.model.placebo.lo} hi={model.model.placebo.hi} />).</p>
                <p>The bench board: share of two-foul starters on the floor in each minute after their second foul. <N>{num(of.clean)}</N> starters in the {of.seasons.join(" and ")} seasons, from games with substitution records. <N>{of.dropped_unclean}</N> more were dropped because their substitution records did not add up. Over the whole stretch they were on the floor for <N>{pc(of.share_of_rest_of_first_half_played)}</N> of the time left before halftime and <N>{pc(of.share_of_second_half_played)}</N> of the second half. Nothing about the player changes at the break.</p>
                <p>Limits: for seasons before <N>2025</N> a starter counts as played if he is named in any play between his second foul and halftime. That rule agrees with substitution records <N>{pc(of.proxy_agreement)}</N> of the time. Coach habit may still be tied to things the model does not see, such as bench depth. The under <N>5</N> minutes row is far from the simple comparison and that gap is not explained. Men&apos;s games only.</p>
                <p>Data: {model.source}. Seasons {model.seasons.join(", ")}.</p>
              </div>
            </details>
          </div>
        </section>
      </div>
    </main>
  );
}
