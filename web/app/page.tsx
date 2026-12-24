"use client";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import model from "../data/model.json";

type Bucket = (typeof model.model.buckets)[number];
const SIT = "#5b6770";
const PLAY = "#c2410c";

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

function PathBars({ sit, play }: { sit: { v: number; lo: number; hi: number }; play: { v: number; lo: number; hi: number } }) {
  const lo = Math.floor(Math.min(sit.lo, play.lo, 0) - 2);
  const hi = Math.ceil(Math.max(sit.hi, play.hi, 0) + 2);
  const X = (v: number) => 90 + ((v - lo) / (hi - lo)) * 500;
  const row = (label: string, p: typeof sit, y: number, color: string) => (
    <g>
      <text x={0} y={y + 22} fontSize={18} fontWeight={700}>{label}</text>
      <rect x={Math.min(X(0), X(p.v))} y={y} width={Math.abs(X(p.v) - X(0))} height={34} fill={color} />
      <line x1={X(p.lo)} x2={X(p.hi)} y1={y + 17} y2={y + 17} stroke="#111" strokeWidth={2} />
      <line x1={X(p.lo)} x2={X(p.lo)} y1={y + 9} y2={y + 25} stroke="#111" strokeWidth={2} />
      <line x1={X(p.hi)} x2={X(p.hi)} y1={y + 9} y2={y + 25} stroke="#111" strokeWidth={2} />
      <text x={600} y={y + 22} fontSize={16}>{pts(p.v)} ({pts(p.lo)} to {pts(p.hi)})</text>
    </g>
  );
  return (
    <svg viewBox="0 0 760 120" style={{ width: "100%" }} role="img" aria-label="Expected final margin if he sits and if he plays">
      <line x1={X(0)} x2={X(0)} y1={0} y2={104} stroke="#999" />
      <text x={X(0)} y={118} fontSize={12} textAnchor="middle" fill="#666">tie game</text>
      {row("Sit", sit, 8, SIT)}
      {row("Play", play, 58, PLAY)}
    </svg>
  );
}

const card = { background: "#fff", border: "1px solid #ddd", borderRadius: 8, padding: 20, margin: "20px 0" } as const;
const small = { color: "#555", fontSize: 14, lineHeight: 1.5 } as const;

export default function Page() {
  const c = model.card!;
  const of = model.on_floor;
  const [secs, setSecs] = useState(c.secs_left_in_half);
  const [margin, setMargin] = useState(c.margin_at_foul);
  const b = model.model.buckets.find((x) => secs >= x.min_secs && secs < x.max_secs)!;
  const p = paths(b, secs, margin, c.strength_gap);
  const verdict = b.hi < 0 ? "Sit him" : b.lo > 0 ? "Play him" : "Too close to call";
  const chart = of.chart.filter((r) => r.share !== null).map((r) => ({ minute: r.minute + 1, share: Math.round((r.share as number) * 100) }));
  const bt = model.backtest;
  const isCard = secs === c.secs_left_in_half && margin === c.margin_at_foul;

  return (
    <main style={{ maxWidth: 820, margin: "0 auto", padding: "24px 16px 60px" }}>
      <h1 style={{ marginBottom: 4 }}>Two Fouls</h1>
      <p style={{ marginTop: 0, fontSize: 18 }}>Your starter just picked up his second foul in the first half. Sit him or play him? The answer, in points.</p>

      <section style={card}>
        <h2 style={{ marginTop: 0 }}>Halftime is a force field</h2>
        <p>
          After a second foul in the first half, starters are on the floor for {pc(of.share_of_rest_of_first_half_played)} of the time left before halftime. In the second half the same players are on for {pc(of.share_of_second_half_played)}. Nothing about the player changes at the break.
        </p>
        <div style={{ height: 280 }}>
          <ResponsiveContainer>
            <BarChart data={chart} margin={{ left: 0, right: 10, top: 10, bottom: 20 }}>
              <CartesianGrid vertical={false} stroke="#eee" />
              <XAxis dataKey="minute" label={{ value: "minute of the game", position: "insideBottom", offset: -10 }} />
              <YAxis unit="%" domain={[0, 100]} />
              <Tooltip formatter={(v) => [`${v}% on the floor`, ""]} labelFormatter={(m) => `Minute ${m}`} />
              <ReferenceLine x={21} stroke="#111" strokeDasharray="4 3" label={{ value: "halftime", position: "top", fontSize: 12 }} />
              <Bar dataKey="share" isAnimationActive={false}>
                {chart.map((r) => <Cell key={r.minute} fill={r.minute <= 20 ? SIT : PLAY} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p style={small}>
          Share of two-foul starters on the floor in each minute after their second foul. {of.clean.toLocaleString()} starters in the {of.seasons.join(" and ")} seasons, from games with substitution records. {of.dropped_unclean} more were dropped because their substitution records did not add up.
        </p>
      </section>

      <section style={card}>
        <h2 style={{ marginTop: 0 }}>{c.team} vs {c.opponent}, January 16, 2024</h2>
        <p>
          {c.player} picks up his second foul with {clock(c.secs_left_in_half)} left in the first half. {c.team} trails by {-c.margin_at_foul}. Expected final margin for {c.team}, each way:
        </p>
        <PathBars sit={p.sit} play={p.play} />
        <p style={{ fontSize: 22, fontWeight: 700, margin: "8px 0" }}>
          {verdict}. Playing him on is worth {pts(b.coef[0])} points ({pts(b.lo)} to {pts(b.hi)}) by the final buzzer.
        </p>
        <p style={small}>
          The verdict uses the range on the gap between the two bars. If that range includes zero the tool says too close to call. Ranges are 90% ranges for the average outcome in this spot, not for one game. This estimate is for games with {b.label}, from {b.n.toLocaleString()} two-foul starters.
        </p>
        <div style={{ display: "flex", gap: 24, flexWrap: "wrap", margin: "12px 0" }}>
          <label>Time left in the half: <b>{clock(secs)}</b><br />
            <input type="range" min={30} max={1170} step={30} value={secs} onChange={(e) => setSecs(+e.target.value)} style={{ width: 300 }} />
          </label>
          <label>Score: <b>{margin === 0 ? "tied" : margin > 0 ? `up ${margin}` : `down ${-margin}`}</b><br />
            <input type="range" min={-20} max={20} value={margin} onChange={(e) => setMargin(+e.target.value)} style={{ width: 300 }} />
          </label>
        </div>
        {!isCard && <p style={small}>You moved the clock or score. This is no longer the real game moment. <button onClick={() => { setSecs(c.secs_left_in_half); setMargin(c.margin_at_foul); }}>Back to the real moment</button></p>}
        <h3>What happened</h3>
        <p>
          He sat until halftime. {c.team} went from down {-c.margin_at_foul} to down {-c.margin_at_half} at the half and lost by {-c.final_margin}. He finished the game with {c.final_fouls} fouls. Afterward his coach said he should have played him with two fouls (<a href="https://thedailyhoosier.com/woodson-acknowledges-he-should-have-played-mackenzie-mgbako-with-two-fouls">The Daily Hoosier</a>).
        </p>
        <p style={small}>
          One game is one game. The model says that across {model.events_in_model.toLocaleString()} such moments, teams whose coaches usually play on did slightly worse than teams whose coaches usually sit. That season {c.team} played a two-foul starter on before halftime in {c.team_played_on} of {c.team_events} cases. There are no substitution records for 2024, so sat here means he was not named in any play between the foul and halftime.
        </p>
      </section>

      <section style={card}>
        <h2 style={{ marginTop: 0 }}>The two numbers behind the bars</h2>
        <p><b>How often does he foul once he has two?</b> Starters who stayed on with two fouls picked up fouls at {of.fouls_per_40_with_two.toFixed(1)} per 40 minutes before halftime. The same players foul at {of.fouls_per_40_season.toFixed(1)} per 40 minutes over the season. {c.player} fouled at {c.season_fouls_per_40.toFixed(1)} per 40 minutes that season. A per-player rate with two fouls is not built yet.</p>
        <ul>
          {of.third_foul_if_played.map((t) => <li key={t.label}>{t.label}: {pc(t.third_before_half)} of those who played on got a third foul before halftime ({t.n.toLocaleString()} players)</li>)}
        </ul>
        <p><b>How much does the team lose with his backup on?</b> Not built yet. It needs the full five players on the floor for each team, and that is the next build step.</p>
      </section>

      <section style={card}>
        <h2 style={{ marginTop: 0 }}>How the estimate works, and the test</h2>
        <p>Coaches choose who to trust with two fouls, so comparing players who sat with players who played is biased. This model compares coaches instead: how often a coach played two-foul starters on in his other games that season. The simple comparison is shown next to it.</p>
        <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 15 }}>
          <thead><tr style={{ textAlign: "left", borderBottom: "1px solid #ccc" }}><th>Points from playing on</th><th>Coach habit model</th><th>Simple comparison (biased)</th></tr></thead>
          <tbody>
            {model.model.buckets.map((x) => <tr key={x.label}><td>{x.label}</td><td>{pts(x.coef[0])} ({pts(x.lo)} to {pts(x.hi)})</td><td>{pts(x.naive)} ({pts(x.naive_lo)} to {pts(x.naive_hi)})</td></tr>)}
            <tr style={{ borderTop: "1px solid #ccc" }}><td>All, seasons {model.model.train_seasons[0]} to {model.model.train_seasons[model.model.train_seasons.length - 1]}</td><td>{pts(model.model.all.effect)} ({pts(model.model.all.lo)} to {pts(model.model.all.hi)})</td><td>{pts(model.model.all.naive)} ({pts(model.model.all.naive_lo)} to {pts(model.model.all.naive_hi)})</td></tr>
            <tr><td>Season the model never saw ({bt.season})</td><td>{pts(bt.model.all.effect)} ({pts(bt.model.all.lo)} to {pts(bt.model.all.hi)})</td><td>{pts(bt.model.all.naive)} ({pts(bt.model.all.naive_lo)} to {pts(bt.model.all.naive_hi)})</td></tr>
          </tbody>
        </table>
        <p>In {bt.season}, {bt.benched.toLocaleString()} starters were benched until halftime after a second foul. {bt.benched_three_or_fewer.toLocaleString()} of them ({pc(bt.benched_three_or_fewer / bt.benched)}) finished with three fouls or fewer, and {bt.benched_fouled_out.toLocaleString()} ({pc(bt.benched_fouled_out / bt.benched)}) fouled out. Of the {bt.played_on.toLocaleString()} who played on, {bt.played_on_fouled_out.toLocaleString()} ({pc(bt.played_on_fouled_out / bt.played_on)}) fouled out.</p>
        <p style={small}>
          Check on the method: the same model pointed at the margin before the foul, which playing on cannot cause, gives {pts(model.model.placebo.effect)} ({pts(model.model.placebo.lo)} to {pts(model.model.placebo.hi)}). Limits: for seasons before 2025 a starter counts as played if he is named in any play between his second foul and halftime. That rule agrees with substitution records {pc(of.proxy_agreement)} of the time. Coach habit may still be tied to things the model does not see, such as bench depth. Men's games only. Data: {model.source}. Seasons {model.seasons.join(", ")}.
        </p>
      </section>
    </main>
  );
}
