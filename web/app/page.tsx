"use client";
import { Children, useRef, useState } from "react";
import model from "../data/model.json";
import roster from "../data/roster.json";
import BenchBoard, { type Minute } from "./BenchBoard";
import Chair, { type Pose } from "./Chair";

// Signed points with a true minus sign. The lamp font has no minus, so lamp readouts swap it back to a hyphen.
const pts = (v: number) => { const t = Math.abs(v).toFixed(1); return (+t === 0 ? "" : v > 0 ? "+" : "\u2212") + t; };
const one = (v: number) => Math.abs(v).toFixed(1);
const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const pc = (v: number) => `${Math.round(v * 100)}%`;
const num = (v: number) => v.toLocaleString("en-US");

// Lamp type is for scoreboard readouts only. Numbers inside sentences are set in the body font, bold.
// The font's own point and colon read as plus signs at small sizes, so those two are drawn as single lamps.
const lamps = (t: string) => t.replace("\u2212", "-").split(/([.:])/).map((x, i) => (x === "." ? <span key={i} className="pt">.</span> : x === ":" ? <span key={i} className="pt co">:</span> : x));
const N = ({ children, className = "n" }: { children: React.ReactNode; className?: string }) => (
  <span className={className}>{Children.map(children, (ch) => (typeof ch === "string" || typeof ch === "number" ? lamps(String(ch)) : ch))}</span>
);
const B = ({ children }: { children: React.ReactNode }) => <b className="nb">{children}</b>;
const Rng = ({ lo, hi }: { lo: number; hi: number }) => <span className="nb">{pts(lo)}&nbsp;to&nbsp;{pts(hi)}</span>;
// The effect of playing on, said as points lost or gained so nobody has to decode a negative.
function Effect({ v, lo, hi, verbs }: { v: number; lo: number; hi: number; verbs: [string, string] }) {
  const range = hi <= 0 ? `${one(hi)} to ${one(lo)}` : lo >= 0 ? `${one(lo)} to ${one(hi)}` : `from a ${one(lo)} point cost to a ${one(hi)} point gain`;
  return <>{v < 0 ? verbs[0] : verbs[1]} <B>{one(v)}&nbsp;points</B> {lo < 0 && hi > 0 ? <>({range})</> : <span className="nb">({range})</span>}</>;
}

// The same effect when its range reaches zero: nothing is proven, so the sentence leads with that.
function Unproven({ v, lo, hi }: { v: number; lo: number; hi: number }) {
  return <>has no proven cost by halftime. The estimate is <B>{one(v)}&nbsp;points</B> {v < 0 ? "lost" : "gained"} (from a {one(lo)} point cost to a {one(hi)} point gain)</>;
}

type Player = [name: string, minutes: number, fouls: number];
type Team = [team: string, players: Player[]];
const seasons = roster.seasons as unknown as Record<string, Team[]>;
const tf = model.third_foul;
// The player number: group and clock band, with third fouls in under 60 seconds on the floor counted.
const tc = model.third_foul_clock;
const bandOf = (secs: number) => (tc.bands.find((b) => secs >= b.min_secs && secs <= b.max_secs) ?? tc.bands[0]).band;
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
// Season label the way a coach says it: the 2024 season is 2023-24.
const yr = (s: string | number) => `${+s - 1}-${String(s).slice(2)}`;
const in100 = (v: number) => Math.round(v * 100);

// A player's foul-rate group, from his season fouls per 40 minutes and the cuts the build fitted.
function groupOf(p: Player) {
  const rate = (p[2] / p[1]) * 40;
  const i = rate <= tf.cuts[0] ? 0 : rate <= tf.cuts[1] ? 1 : 2;
  return { rate, name: tc.fit.by_group[i].group, all: tc.fit.by_group[i] };
}
const cell = (group: string, band: string) => ({
  fit: tc.fit.cells.find((x) => x.group === group && x.band === band)!,
  test: tc.test.cells.find((x) => x.group === group && x.band === band)!,
});

export default function Page() {
  const c = model.card!;
  const of = model.on_floor;
  const all = model.model.all;
  const bt = model.backtest;
  const ho = model.holdout;
  const train = model.model.train_seasons;
  const shrink = model.model.shrink;
  const minutes = of.chart.filter((r) => r.share !== null) as Minute[];
  const share = (m: number) => Math.round(minutes.find((r) => r.minute === m)!.share * 100);
  const cardSeason = String(new Date(`${c.date}T12:00:00Z`).getUTCFullYear());
  const cardIdx = Math.max(0, (seasons[cardSeason].find((t) => t[0] === c.team)?.[1] ?? []).findIndex((p) => p[0] === c.player));

  const [minute, setMinute] = useState(19);
  const [season, setSeason] = useState(cardSeason);
  const [team, setTeam] = useState(c.team);
  const [idx, setIdx] = useState(cardIdx);
  const cardBand = bandOf(c.secs_left_in_half);
  const [band, setBand] = useState(cardBand);
  const methods = useRef<HTMLDetailsElement>(null);

  const teams = seasons[season];
  const players = (teams.find((t) => t[0] === team) ?? teams[0])[1];
  const player = players[Math.min(idx, players.length - 1)];
  const g = groupOf(player);
  const k = cell(g.name, band);
  const bandLabel = tc.bands.find((b) => b.band === band)!.label;
  const isCard = season === cardSeason && team === c.team && player[0] === c.player && band === cardBand;
  const pickSeason = (s: string) => { setSeason(s); if (!seasons[s].some((t) => t[0] === team)) setTeam(seasons[s][0][0]); setIdx(0); };

  // The call reads the range at the one decimal the page prints, the same rule the build uses for "proven".
  const lo = +all.lo.toFixed(1), hi = +all.hi.toFixed(1);
  const call = hi < 0 ? "Sit" : lo > 0 ? "Play" : "Too close to call";
  const pose: Pose = hi < 0 ? "sit" : lo > 0 ? "play" : "close";
  const last = c.player.split(" ").pop();
  const day = new Date(`${c.date}T12:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
  const cutText = [`up to ${tf.cuts[0]}`, `${tf.cuts[0]} to ${tf.cuts[1]}`, `above ${tf.cuts[1]}`];

  return (
    <main>
      <header className="top wrap">
        <Chair pose={minute < 20 ? "sit" : "shut"} size={34} />
        <span>Two Fouls</span>
      </header>
      <section className="first wrap">
        <div className="lede">
          <h1><span className="nb">{share(19)}%</span> of <span className="nb">two-foul</span> starters are on the floor before <span className="nb">halftime<span className="pt">.</span></span> One minute later, <span className="nb">{share(20)}%<span className="pt">.</span></span></h1>
        </div>
        <BenchBoard data={minutes} m={minute} onMinute={setMinute} />
      </section>

      <div className="below wrap">
        <section className="band" id="points">
          <h2>What playing him on is worth</h2>
          <div className="verdict">
            <Chair pose={pose} size={72} />
            <p>
              <span className="call" data-testid="call" data-lo={lo} data-hi={hi}>{call}</span>
              <span data-testid="points-line">
                Playing a two-foul starter on {all.proven ? <><Effect v={all.effect} lo={all.lo} hi={all.hi} verbs={["cost his team", "gained his team"]} /> by halftime</> : <Unproven v={all.effect} lo={all.lo} hi={all.hi} />}, across <B>{num(all.n)}</B>&nbsp;second fouls, {train[0]} to {train[train.length - 1]}.
              </span>
            </p>
          </div>
          <div className="narrow">
            <p className="small">
              {shrink.answer === "cannot tell" ? "The data cannot tell whether that changes as the half runs out, so this is one number for every clock time." : shrink.answer === "yes" ? "The cost shrinks as the half runs out." : "The cost grows as the half runs out."}{" "}
              Tested on <B>{ho.season}</B>, a season held out of the fit (<B>{num(ho.n)}</B> second fouls): with the play-on term the model misses the halftime margin by <B>{ho.rmse_model.toFixed(2)}</B> points. Without it the miss is <B>{ho.rmse_baseline.toFixed(2)}</B>.
            </p>
          </div>
        </section>

        <section className="band" id="game">
          <h2>One real case: {c.team} vs {c.opponent}, {day}</h2>
          <div className="statrow" aria-label={`${c.player}, 2 fouls, ${clock(c.secs_left_in_half)} left in the first half, trailing by ${-c.margin_at_foul}`}>
            <div><span className="cap">Player</span><span className="name">{last}</span></div>
            <div><span className="cap">Fouls</span><N>2</N></div>
            <div><span className="cap">Left in <br />1st half</span><N>{clock(c.secs_left_in_half)}</N></div>
            <div><span className="cap">Trailing by</span><N>{-c.margin_at_foul}</N></div>
          </div>
          <div className="narrow">
            <h3>If he plays on: his chance of a third foul before halftime</h3>
            <div className="pick">
              <label><span className="cap">Season</span>
                <select data-testid="season" value={season} onChange={(e) => pickSeason(e.target.value)}>
                  {Object.keys(seasons).map((s) => <option key={s} value={s}>{yr(s)}</option>)}
                </select>
              </label>
              <label><span className="cap">Team</span>
                <select data-testid="team" value={team} onChange={(e) => { setTeam(e.target.value); setIdx(0); }}>
                  {teams.map((t) => <option key={t[0]} value={t[0]}>{t[0]}</option>)}
                </select>
              </label>
              <label><span className="cap">Player</span>
                <select data-testid="player" value={Math.min(idx, players.length - 1)} onChange={(e) => setIdx(+e.target.value)}>
                  {players.map((p, i) => <option key={i} value={i}>{p[0]}</option>)}
                </select>
              </label>
              <label><span className="cap">Second foul with</span>
                <select data-testid="clock" value={band} onChange={(e) => setBand(e.target.value)}>
                  {tc.bands.map((b) => <option key={b.band} value={b.band}>{cap(b.label)}</option>)}
                </select>
              </label>
            </div>
            <div className="chance" aria-live="polite">
              <p className="big" data-testid="third-chance"><N>{in100(k.fit.rate)}</N> in 100</p>
              <p data-testid="foul-group">
                <b>{cap(g.name)} foul-rate group, second foul with {bandLabel}.</b> {player[0]}: <B>{g.rate.toFixed(1)}</B> fouls per 40 minutes over <B>{num(player[1])}</B> minutes in {yr(season)}.
              </p>
              <p className="small">
                Fitted on {tc.fit_seasons.join(", ")}: <B>{num(tc.fit.n)}</B> starters who played on after a second foul, <B>{num(k.fit.n)}</B> of them in this group and clock band. In {tc.test_season}, a season the fit did not use, the real figure for this group and band was <B>{in100(k.test.actual)}</B> in 100 (<span className="nb">{in100(k.test.actual_lo)} to {in100(k.test.actual_hi)}</span>, <B>{num(k.test.n)}</B> starters). Over all clock times this group is at <B>{in100(g.all.rate)}</B> in 100. The number does not move with the score. Pick any team and player with {tc.min_minutes} minutes or more.
                {!isCard && <>{" "}<button className="reset" onClick={() => { setSeason(cardSeason); setTeam(c.team); setIdx(cardIdx); setBand(cardBand); }}>Back to {last}</button></>}
              </p>
            </div>
            <h3>What his coach said</h3>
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
              He sat until halftime. {c.team} went from down <B>{-c.margin_at_foul}</B> to down <B>{-c.margin_at_half}</B> at the half and lost by <B>{-c.final_margin}</B>. He finished the game with <B>{c.final_fouls}</B> fouls.
            </p>
            <details>
              <summary>One game is one game</summary>
              <div className="small">
                <p>That season {c.team} played a two-foul starter on before halftime in <B>{c.team_played_on}</B> of <B>{c.team_events}</B> cases. There are no substitution records for <B>2024</B>, so sat here means he was not named in any play between the foul and halftime. The model cannot say this game would have gone another way.</p>
              </div>
            </details>
          </div>
        </section>

        <section className="band">
          <div className="narrow">
            <h2>Third foul before halftime, by foul-rate group and clock</h2>
            <p>Starters who played on after a second foul: {tf.played_on_secs} seconds or more on the floor before halftime, or a third foul sooner than that. Groups are cut by fouls per 40 minutes. The clock is the time left in the half at the second foul. Fitted on {tc.fit_seasons.join(", ")}. Under each figure is what happened in {tc.test_season}.</p>
            <table data-testid="clock-table">
              <thead>
                <tr><th className="cap">Group</th>{tc.bands.map((b) => <th key={b.band} className="cap">{cap(b.label)}</th>)}</tr>
              </thead>
              <tbody>
                {tc.fit.by_group.map((f, i) => (
                  <tr key={f.group}>
                    <td>{cap(f.group)}<span className="rng">{cutText[i]} per 40</span></td>
                    {tc.bands.map((b) => { const x = cell(f.group, b.band); return (
                      <td key={b.band}><N>{pc(x.fit.rate)}</N><span className="rng">{tc.test_season}: {pc(x.test.actual)}, {num(x.test.n)} starters</span></td>
                    ); })}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="small">
              Tested on <B>{num(tc.test.n)}</B> starters in {tc.test_season}. One rate for everyone (<B>{pc(tc.baseline_rate)}</B>) misses a cell&apos;s real rate by <B>{(tc.test.gap_one_rate * 100).toFixed(1)}</B> in 100. His group&apos;s rate alone misses by <B>{(tc.test.gap_group * 100).toFixed(1)}</B>. Group and clock together miss by <B>{(tc.test.gap_group_and_clock * 100).toFixed(1)}</B>. The fit is small: <B>{num(tc.fit.n)}</B> starters from the <B>{num(tf.fit.games_with_subs)}</B> games in {tc.fit_seasons.join(", ")} with substitution records. It uses one term for the group and one for the clock, so the nine figures are not nine separate counts. {tc.test_season} ran higher than the fit in most cells.
            </p>
            <p className="small">
              <B>{num(tc.fit.quick_third_fouls)}</B> of the fitted starters and <B>{num(tc.test.quick_third_fouls)}</B> of the {tc.test_season} starters picked up the third foul in under {tf.played_on_secs} seconds on the floor. Leaving them out, as an earlier count on this page did, gives group rates of {tf.fit.by_group.map((f) => pc(f.rate)).join(", ")} in place of {tc.fit.by_group.map((f) => pc(f.rate)).join(", ")} over all clock times.
            </p>
          </div>
        </section>

        <section className="band">
          <h2>Points from playing on: the simple count and the corrected one</h2>
          <div className="pair narrow">
            <div><span className="cap">Simple comparison (biased)</span><N>{pts(all.naive)}</N><span className="small"><Rng lo={all.naive_lo} hi={all.naive_hi} /></span></div>
            <div><span className="cap">Coach habit model</span><N>{pts(all.effect)}</N><span className="small"><Rng lo={all.lo} hi={all.hi} /></span></div>
          </div>
          <div className="narrow">
            <p>Coaches choose who to trust with two fouls, so comparing players who sat with players who played is biased. This model compares coaches instead: how often a coach played two-foul starters on in his other games that season. Points are the change in margin from the second foul to halftime.</p>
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
                  <td>{bt.season} season alone, fitted again</td>
                  <td><N>{pts(bt.model.all.effect)}</N><span className="rng"><Rng lo={bt.model.all.lo} hi={bt.model.all.hi} /></span></td>
                  <td><N>{pts(bt.model.all.naive)}</N><span className="rng"><Rng lo={bt.model.all.naive_lo} hi={bt.model.all.naive_hi} /></span></td>
                </tr>
              </tbody>
            </table>
            <p>
              In <B>{bt.season}</B>, <B>{num(bt.benched)}</B> starters were benched until halftime after a second foul. <B>{num(bt.benched_three_or_fewer)}</B> of them (<B>{pc(bt.benched_three_or_fewer / bt.benched)}</B>) finished with three fouls or fewer, and <B>{num(bt.benched_fouled_out)}</B> (<B>{pc(bt.benched_fouled_out / bt.benched)}</B>) fouled out. Of the <B>{num(bt.played_on)}</B> who played on, <B>{num(bt.played_on_fouled_out)}</B> (<B>{pc(bt.played_on_fouled_out / bt.played_on)}</B>) fouled out.
            </p>
            <details id="methods" ref={methods}>
              <summary>Methods and limits</summary>
              <div className="small">
                <p>Check on the method: the same model pointed at the margin before the foul, which playing on cannot cause, gives <B>{pts(model.model.placebo.effect)}</B> (<Rng lo={model.model.placebo.lo} hi={model.model.placebo.hi} />).</p>
                <p>Does the effect change with the clock? Under 5 minutes minus over 10 minutes is <B>{pts(shrink.change)}</B> points (<Rng lo={shrink.lo} hi={shrink.hi} />). That range includes zero.</p>
                <p>The bench board: share of two-foul starters on the floor in each minute after their second foul. <B>{num(of.clean)}</B> starters in the {of.seasons.join(" and ")} seasons, from games with substitution records. <B>{of.dropped_unclean}</B> more were dropped because their substitution records did not add up. Over the whole stretch they were on the floor for <B>{pc(of.share_of_rest_of_first_half_played)}</B> of the time left before halftime and <B>{pc(of.share_of_second_half_played)}</B> of the second half. Second-half lamps count every starter who had two fouls by halftime. Some have more by then.</p>
                <p>The player number: his group comes from his fouls per 40 minutes over the whole season picked. The fitted groups used each player&apos;s other games only. The chance is for starters who played on. It is not the chance for a starter who sits.</p>
                <p>Limits: for seasons before <B>2025</B> a starter counts as played if he is named in any play between his second foul and halftime. That rule agrees with substitution records <B>{pc(of.proxy_agreement)}</B> of the time. Coach habit may still be tied to things the model does not see, such as bench depth. The tool does not measure how much a team loses with the backup on the floor. That needs all five players on the floor for each team. Men&apos;s games only. First half only.</p>
                <p>Data: {model.source}. Seasons {model.seasons.join(", ")}.</p>
              </div>
            </details>
          </div>
        </section>
        <footer className="foot">
          <span>Two Fouls.</span> <a href="#methods" onClick={() => { if (methods.current) methods.current.open = true; }}>Methods and limits</a>
        </footer>
      </div>
    </main>
  );
}
