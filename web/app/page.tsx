"use client";
import { Children, useEffect, useMemo, useRef, useState } from "react";
import model from "../data/model.json";
import planning from "../data/planning.json";
import roster from "../data/roster.json";
import { TAGLINE } from "./tagline";
import Answer, { LEFT, RISKS } from "./Answer";
import Cabinet, { type Minute, type Move } from "./Cabinet";
import type { ChairPose } from "./scene";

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
  return <>has no proven cost by halftime. The estimate is <B>{one(v)}&nbsp;points</B>{+one(v) === 0 ? "" : v < 0 ? " lost" : " gained"} (from a {one(lo)} point cost to a {one(hi)} point gain)</>;
}

type Player = [name: string, minutes: number, fouls: number];
type Team = [team: string, players: Player[], few: string[]];
const seasons = roster.seasons as unknown as Record<string, Team[]>;
// Newest first. A season newer than the test season is still being played, so its minutes stop at the newest box score.
const seasonList = Object.keys(seasons).sort((a, b) => +b - +a);
const through = roster.through as Record<string, string>;
const longDay = (d: string) => new Date(`${d}T12:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
const REPO = "https://github.com/anudeep-bonagiri/two-fouls";
const HOOP_VISION = "https://hoopvision.substack.com/p/foul-trouble-and-the-auto-bench";
// The player number: third fouls per minute on the floor for his foul-rate group, times the minutes picked.
const tf = model.third_foul;
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
// Season label the way a coach says it: the 2024 season is 2023-24.
const yr = (s: string | number) => `${+s - 1}-${String(s).slice(2)}`;
const in100 = (v: number) => Math.round(v * 100);

// A player's foul-rate group, from his season fouls per 40 minutes and the cuts the build fitted.
function groupOf(p: Player) {
  const rate = (p[2] / p[1]) * 40;
  const i = rate <= tf.fit.cuts[0] ? 0 : rate <= tf.fit.cuts[1] ? 1 : 2;
  return { i, rate, name: tf.fit.by_group[i].group, fit: tf.fit.by_group[i], points: tf.test.by_group[i].points };
}
// Minutes to the nearest half, the way a coach would say them.
const halves = (m: number) => { const r = Math.round(m * 2) / 2; return r % 1 ? `${Math.floor(r)}\u00bd` : `${r}`; };

// Which sockets go dark. A fixed shuffle, so the same count always shows the same lamps and a bigger count only adds to it.
function shuffled(seed: string) {
  let h = 2166136261;
  for (const ch of seed) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  const rnd = () => { h = Math.imul(h ^ (h >>> 15), h | 1); h ^= h + Math.imul(h ^ (h >>> 7), h | 61); return ((h ^ (h >>> 14)) >>> 0) / 4294967296; };
  const a = Array.from({ length: 100 }, (_, i) => i);
  for (let i = 99; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
const BENCH = shuffled("chair six");
const darkMask = (order: number[], dark: number) => { const m = new Uint8Array(100); for (let i = 0; i < dark; i++) m[order[i]] = 1; return m; };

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
  const fewer = (m: number) => Math.round(minutes.find((r) => r.minute === m)!.fewer * 100);
  const cardSeason = String(new Date(`${c.date}T12:00:00Z`).getUTCFullYear());
  const cardIdx = Math.max(0, (seasons[cardSeason].find((t) => t[0] === c.team)?.[1] ?? []).findIndex((p) => p[0] === c.player));

  const [minute, setMinute] = useState(19);
  const [mode, setMode] = useState<"bench" | "player">("bench");
  const [roll, setRoll] = useState(0);
  const [sound, setSound] = useState(true);
  const [note, setNote] = useState("");
  const move = useRef<Move>("intro");
  const timer = useRef(0);
  const [season, setSeason] = useState(cardSeason);
  const [team, setTeam] = useState(c.team);
  const [idx, setIdx] = useState(cardIdx);
  const cardMins = 8;
  const [mins, setMins] = useState(cardMins);
  const [left, setLeft] = useState(c.secs_left_in_half);
  const [risk, setRisk] = useState(planning.opens_on);
  const [touched, setTouched] = useState(false);
  const methods = useRef<HTMLDetailsElement>(null);
  const stage = useRef<HTMLDivElement>(null);

  const teams = seasons[season];
  const [, players, few] = teams.find((t) => t[0] === team) ?? teams[0];
  const player = players[Math.min(idx, players.length - 1)];
  const g = groupOf(player);
  const at = g.points.find((x) => x.minutes === mins)!;
  const isCard = season === cardSeason && team === c.team && player[0] === c.player;
  // A new season keeps the same player when he is in it, on this team first, then on any other. When he is not, the page says who it shows instead.
  const pickSeason = (s: string) => {
    const has = (x?: Team) => (x ? x[1].findIndex((p) => p[0] === player[0]) : -1);
    const same = seasons[s].find((x) => x[0] === team);
    const where = has(same) >= 0 ? same : seasons[s].find((x) => has(x) >= 0);
    const to = where ?? same ?? seasons[s][0];
    setSeason(s); setTeam(to[0]); setIdx(Math.max(0, has(to)));
    setNote(where ? (to[0] === team ? "" : `${player[0]} is at ${to[0]} in ${yr(s)}.`) : `${player[0]} has no numbers for ${yr(s)}. This is ${to[1][0][0]}, ${to[0]}.`);
  };

  // The call reads the range at the one decimal the page prints, the same rule the build uses for "proven".
  const lo = +all.lo.toFixed(1), hi = +all.hi.toFixed(1);
  const call = hi < 0 ? "Sit" : lo > 0 ? "Play" : "Too close to call";
  const last = c.player.split(" ").pop();
  const day = longDay(c.date);
  const live = +season > tf.test_season;
  const pt = planning.test, pz = planning.prize;
  const bz = model.buzzer, eg = model.early_groups;
  const spots = tf.test.by_group.flatMap((x) => x.points), higher = spots.filter((x) => x.actual > x.fitted);
  const cutText = [`up to ${tf.fit.cuts[0]}`, `${tf.fit.cuts[0]} to ${tf.fit.cuts[1]}`, `above ${tf.fit.cuts[1]}`];


  // The board: the bench at one minute of the game, or 100 starters from one player's foul-rate group.
  const lit = share(minute);
  const fouls = in100(at.fitted);
  const plan = in100(planning.by_group[g.i].chance[tf.minutes.indexOf(mins)]);
  const now = planning.test.by_group[g.i].points[tf.minutes.indexOf(mins)];
  const everyone = in100(1 - Math.exp((-tf.fit.per_40 * mins) / 40));
  const seed = `${season} ${team} ${player[0]} ${roll}`;
  const mask = useMemo(() => (mode === "bench" ? darkMask(BENCH, 100 - lit) : darkMask(shuffled(seed), fouls)), [mode, lit, fouls, seed]);
  const chair: ChairPose = mode === "bench" ? (minute < 20 ? "open" : "shut") : hi < 0 ? "towel" : lo > 0 ? "shut" : "rock";
  const boardClock: [string, string] = mode === "bench" ? [`${(minute < 20 ? 20 : 40) - minute}:00`, minute < 20 ? "left, 1st half" : "left, 2nd half"]
    : [`${mins}:00`, "more on the floor"];

  useEffect(() => () => clearTimeout(timer.current), []);
  // The pick lives in the address, so a reload or a shared link opens on the same player.
  useEffect(() => {
    if (touched || mode === "player") history.replaceState(null, "", `#pick=${[season, team, player[0], mins, left, in100(risk)].map((x) => encodeURIComponent(x)).join("/")}`);
  }, [touched, mode, season, team, player, mins, left, risk]);
  useEffect(() => {
    const [s, t, name, m, l, k] = (location.hash.match(/^#pick=(.+)$/)?.[1] ?? "").split("/").map((x) => { try { return decodeURIComponent(x); } catch { return ""; } });
    const i = seasons[s]?.find((x) => x[0] === t)?.[1].findIndex((p) => p[0] === name) ?? -1;
    if (i < 0 || !tf.minutes.includes(+m)) return;
    setSeason(s); setTeam(t); setIdx(i); setMins(+m);
    if (LEFT.includes(+l)) setLeft(+l);
    if (RISKS.includes(+k / 100)) setRisk(+k / 100);
    toPlayer(false);
  }, []);
  const toPlayer = (go = true) => {
    move.current = "player";
    setMode("player");
    setMinute(19); // his second foul is a first half foul, so the clock strip goes back before halftime
    // The cabinet makes room for the scorer's table, so the board and the picker share one screen.
    if (go) requestAnimationFrame(() => window.scrollTo({ top: stage.current?.offsetTop ?? 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }));
  };
  const onHorn = () => {
    clearTimeout(timer.current);
    if (mode === "player") { move.current = "player"; setRoll((r) => r + 1); }
    else if (minute >= 20) toPlayer();
    else { move.current = "horn"; setMinute(20); timer.current = window.setTimeout(() => toPlayer(), 4500); }
  };
  const onMinute = (m: number) => { clearTimeout(timer.current); move.current = "scrub"; setMode("bench"); setMinute(m); };
  const pick = (f: () => void) => { clearTimeout(timer.current); f(); toPlayer(); };
  // The answer's own pickers change the numbers above the board and leave the board where it is.
  const ask = (f: () => void) => { clearTimeout(timer.current); f(); setTouched(true); };
  const openMethods = () => { if (methods.current) methods.current.open = true; };

  return (
    <main>
      <Answer name={player[0]} group={g.i} left={left} risk={risk} call={call} pickers={<>
        <label><span className="cap">Season</span>
          <select data-testid="a-season" value={season} onChange={(e) => ask(() => pickSeason(e.target.value))}>
            {seasonList.map((s) => <option key={s} value={s}>{yr(s)}{+s > tf.test_season ? ", so far" : ""}</option>)}
          </select>
        </label>
        <label><span className="cap">Team</span>
          <select data-testid="a-team" value={team} onChange={(e) => ask(() => { setTeam(e.target.value); setIdx(0); setNote(""); })}>
            {teams.map((t) => <option key={t[0]} value={t[0]}>{t[0]}</option>)}
          </select>
        </label>
        <label><span className="cap">Player</span>
          <select data-testid="a-player" value={Math.min(idx, players.length - 1)} onChange={(e) => ask(() => { setIdx(+e.target.value); setNote(""); })}>
            {players.map((p, i) => <option key={i} value={i}>{p[0]}</option>)}
          </select>
        </label>
        <label><span className="cap">Left in the half</span>
          <select data-testid="left" value={left} onChange={(e) => ask(() => setLeft(+e.target.value))}>
            {LEFT.map((x) => <option key={x} value={x}>{clock(x)}</option>)}
          </select>
        </label>
        <label><span className="cap">Risk you accept</span>
          <select data-testid="risk" value={risk} onChange={(e) => ask(() => setRisk(+e.target.value))}>
            {RISKS.map((x) => <option key={x} value={x}>{in100(x)} in 100</option>)}
          </select>
        </label>
      </>} />
      <div ref={stage}>
      <Cabinet
        data={minutes} minute={minute} mode={mode} mask={mask} move={move} chair={chair} lit={lit} dark={mode === "bench" ? 100 - lit : fouls}
        before={share(19)} after={share(20)} name={player[0]} mins={mins} clock={boardClock}
        sound={sound} onSound={() => setSound((s) => !s)} onHorn={onHorn} onMinute={onMinute} onMethods={openMethods}
        sub={mode === "player"
          ? (isCard ? <>Example: {c.team} vs {c.opponent}, {clock(c.secs_left_in_half)} left in the half. Pick your own player below.</> : note ? <>{note}</> : null)
          : <><b>What coaches do now</b>{`Men’s college basketball. ${num(of.clean)} two-foul starters, ${of.seasons.map(yr).join(" and ")}.`}</>}
        line={mode === "player"
          ? <>Plan with <b>{plan}</b>. Each lamp is a starter with a foul rate like his. For all starters it is <b>{everyone}</b> in 100.</>
          : minute < 20
            ? <>Starters with fewer fouls: <b>{100 - fewer(minute)}</b> in 100 are off.</>
            : <>Starters with fewer fouls: <b>{100 - fewer(minute)}</b> in 100 are off. The fouls did not go away.</>}
      />
      </div>

      <section className="desk" id="points">
        <div className="top">
          <div className="verdict">
          <p className="cap">All starters, points by halftime</p>
          <div className="poss">
            <i className="arw" data-lit={hi < 0} aria-hidden="true" /><span className="end">Sit</span>
            <strong className="call" data-testid="call" data-lo={lo} data-hi={hi}>{call}</strong>
            <span className="end">Play</span><i className="arw r" data-lit={lo > 0} aria-hidden="true" />
          </div>
          </div>
          <div className="prompt">
            <p className="cap">Pick your player</p>
            <div className="pick">
              <label><span className="cap">Season</span>
                <select data-testid="season" value={season} onChange={(e) => pick(() => pickSeason(e.target.value))}>
                  {seasonList.map((s) => <option key={s} value={s}>{yr(s)}{+s > tf.test_season ? ", so far" : ""}</option>)}
                </select>
              </label>
              <label><span className="cap">Team</span>
                <select data-testid="team" value={team} onChange={(e) => pick(() => { setTeam(e.target.value); setIdx(0); setNote(""); })}>
                  {teams.map((t) => <option key={t[0]} value={t[0]}>{t[0]}</option>)}
                </select>
              </label>
              <label><span className="cap">Player</span>
                <select data-testid="player" value={Math.min(idx, players.length - 1)} onChange={(e) => pick(() => { setIdx(+e.target.value); setNote(""); })}>
                  {players.map((p, i) => <option key={i} value={i}>{p[0]}</option>)}
                </select>
              </label>
              <label><span className="cap">He plays</span>
                <select data-testid="minutes" value={mins} onChange={(e) => pick(() => setMins(+e.target.value))}>
                  {tf.minutes.map((m) => <option key={m} value={m}>{m} more minutes</option>)}
                </select>
              </label>
            </div>
          </div>
        </div>

        <div className="wrap">
          <div className="chance" aria-live="polite">
            <h2>If he plays {mins} more minutes before halftime: his chance of a third foul</h2>
            <p className="big" data-testid="third-chance"><N>{fouls}</N> in 100</p>
            <p className="lead" data-testid="plan">Plan with <B>{plan} in 100</B>. The {fouls} is the first fit, and it ran low on the next two seasons.</p>
            <p className="lead" data-testid="one-in-five">Starters like him reach <B>1 in 5</B> after about <B>{halves(g.fit.minutes_to_1_in_5)}</B> more minutes. On the plan it is <B>{clock(Math.floor(planning.by_group[g.i].minutes_to_1_in_5 * 2) * 30)}</B>.</p>
            <p data-testid="foul-group">
              <b>{cap(g.name)} foul-rate group.</b> {player[0]}: <B>{g.rate.toFixed(1)}</B> fouls per 40 minutes over <B>{num(player[1])}</B> minutes in {yr(season)}{live && <>, through {longDay(through[season])}</>}.
            </p>
            <p className="small">
              {live && <>It is early: of the players with {tf.min_minutes} minutes by December 23 last season, <B>{in100(eg.changed)}</B> in 100 ended it in another group. The rates are not from {yr(season)}. They are fitted on {tf.fit_seasons.map(yr).join(", ")} and checked on {yr(tf.test_season)}. </>}In {yr(tf.test_season)}, a season the fit did not use, the real figure for this group at {mins} minutes was <B>{in100(at.actual)}</B> in 100 (<span className="nb">{in100(at.actual_lo)} to {in100(at.actual_hi)}</span>), with <B>{num(at.still_on)}</B> starters still on the floor by then. In {yr(pt.season)}, through {longDay(pt.through)}, it was <B>{in100(now.actual)}</B> (<span className="nb">{in100(now.actual_lo)} to {in100(now.actual_hi)}</span>). Only minutes on the floor count. The number does not move with the score.
              {!isCard && <>{" "}<button className="reset" onClick={() => pick(() => { setSeason(cardSeason); setTeam(c.team); setIdx(cardIdx); setMins(cardMins); setNote(""); })}>Back to {last}</button></>}
            </p>
            {few.length > 0 && <p className="small"><b>Not enough minutes</b> for a number (under {tf.min_minutes}), {team}, {yr(season)}: {few.join(", ")}.</p>}
          </div>

          <div className="worth" id="worth">
            <h2>What playing him on is worth</h2>
            <p className="lead" data-testid="points-line">
              Playing a two-foul starter on {all.proven ? <><Effect v={all.effect} lo={all.lo} hi={all.hi} verbs={["cost his team", "gained his team"]} /> by halftime</> : <Unproven v={all.effect} lo={all.lo} hi={all.hi} />}, across <B>{num(all.n)}</B>&nbsp;second fouls, {yr(train[0])} to {yr(train[train.length - 1])}.
            </p>
            <p className="small">
              {shrink.answer === "cannot tell" ? "The data cannot tell whether that changes as the half runs out, so this is one number for every clock time." : shrink.answer === "yes" ? "The cost shrinks as the half runs out." : "The cost grows as the half runs out."}{" "}
              Tested on <B>{yr(ho.season)}</B>, a season held out of the fit (<B>{num(ho.n)}</B> second fouls): with the play-on term the model misses the halftime margin by <B>{ho.rmse_model.toFixed(2)}</B> points. Without it the miss is <B>{ho.rmse_baseline.toFixed(2)}</B>.
            </p>
            <blockquote>&ldquo;I probably should have played, not Ware, but Mac (Mgbako) a little more even with the two fouls, but I elected not to do that.&rdquo;</blockquote>
            <p className="by">
              Mike Woodson, {c.team} coach, after {c.team} vs {c.opponent}, {day}.{" "}
              <a href="https://www.thedailyhoosier.com/woodson-acknowledges-he-should-have-played-mackenzie-mgbako-with-two-fouls" target="_blank" rel="noopener noreferrer">The Daily Hoosier</a>
            </p>
          </div>
        </div>
      </section>

      <div className="below wrap">
        <p className="lead">{TAGLINE}</p>
        <p data-testid="sat-count">
          The <B>{num(pz.sat)}</B> starters who never came back before halftime in {yr(pz.season)} had a minute or more left. At {in100(risk)} in 100, each could have played <B>{pz.by_risk[RISKS.indexOf(risk)].minutes_each.toFixed(1)}</B> more minutes on average. That is a count from the planning rates. It does not say what playing them would have done to the score. No coach has used this page yet.
        </p>
        <details id="plan">
          <summary>The planning number, and how it was checked</summary>
          <div>
            <p>The first fit read low in {yr(tf.test_season)}. One likely reason: its substitution records start on February 11, and two-foul starters foul faster early in the season. So the plan raises every rate by <B>{Math.round(planning.raise * 100 - 100)}%</B>, learned on {yr(planning.learn_season)} through {longDay(planning.learn_through)}. I wrote down the pass mark, then scored it once on <B>{num(pt.n)}</B> starters from {yr(pt.season)}, through {longDay(pt.through)}.</p>
            <table data-testid="risk-table">
              <thead><tr><th className="cap">Risk picked</th><th className="cap">Really had a third, {yr(pt.season)}</th>{pt.risk_check[0].by_group.map((_, i) => <th key={i} className="cap">{cap(tf.fit.by_group[i].group)}</th>)}</tr></thead>
              <tbody>
                {pt.risk_check.map((x) => (
                  <tr key={x.risk}><td>{in100(x.risk)} in 100</td><td><N>{in100(x.real)}</N></td>{x.by_group.map((y, i) => <td key={i}><b>{in100(y.real)}</b><span className="rng">at {y.minutes.toFixed(1)} min</span></td>)}</tr>
                ))}
              </tbody>
            </table>
            <p>Over the {pt.points} points in the minutes table below, the real chance was <B>{(pt.gap_planned * 100).toFixed(1)}</B> in 100 above the plan on average. It was <B>{(pt.gap_fitted * 100).toFixed(1)}</B> above the first fit. Both of my other marks held too.</p>
            <p>Where it is weak: starters who rarely foul ran above the plan this season, <B>{in100(pt.risk_check[2].by_group[0].real)}</B> in 100 where it said {in100(pt.risk_check[2].risk)}. And the check covers November and December only. The later months of last season ran lower.</p>
          </div>
        </details>
        <details id="sitting">
          <summary>What sitting gave up in {yr(planning.sitting.season)}</summary>
          <div>
            <table data-testid="sit-table">
              <thead><tr><th className="cap">Left at the second foul</th><th className="cap">Minutes given up</th><th className="cap">Fouled out, sat</th><th className="cap">Fouled out, came back</th></tr></thead>
              <tbody>
                {planning.sitting.bands.map((x) => (
                  <tr key={x.label}><td>{cap(x.label)}</td><td><N>{x.minutes_less.toFixed(1)}</N><span className="rng">{x.minutes_less_lo.toFixed(1)} to {x.minutes_less_hi.toFixed(1)}</span></td><td><b>{in100(x.fouled_out_sat)} in 100</b><span className="rng">{num(x.sat)} starters</span></td><td><b>{in100(x.fouled_out_came_back)} in 100</b><span className="rng">{num(x.came_back)} starters</span></td></tr>
                ))}
              </tbody>
            </table>
            <p>Each starter&apos;s minutes in the game are set against his average in his other games. Those who sat to halftime ended further below it than those who came back in. The gap is the minutes given up. The two groups fouled out about equally often.</p>
            <p className="small">Coaches chose who sat, so this is what happened, not proof of what sitting causes.</p>
          </div>
        </details>
        <details id="game">
          <summary>One real case: {c.team} vs {c.opponent}, {day}</summary>
          <div>
            <div className="statrow" aria-label={`${c.player}, 2 fouls, ${clock(c.secs_left_in_half)} left in the first half, trailing by ${-c.margin_at_foul}`}>
              <div><span className="cap">Player</span><span className="name">{last}</span></div>
              <div><span className="cap">Fouls</span><N>2</N></div>
              <div><span className="cap">Left in <br />1st half</span><N>{clock(c.secs_left_in_half)}</N></div>
              <div><span className="cap">Trailing by</span><N>{-c.margin_at_foul}</N></div>
            </div>
            <h3>What happened</h3>
            <div className="statrow">
              <div><span className="cap">At the foul</span><N>{c.margin_at_foul}</N></div>
              <div><span className="cap">At the half</span><N>{c.margin_at_half}</N></div>
              <div><span className="cap">Final</span><N>{c.final_margin}</N></div>
              <div><span className="cap">His fouls</span><N>{c.final_fouls}</N></div>
            </div>
            <p>
              He sat for about 12 minutes and came back with <B>3:33</B> left in the half (<a href="https://www.thedailyhoosier.com/woodson-acknowledges-he-should-have-played-mackenzie-mgbako-with-two-fouls" target="_blank" rel="noopener noreferrer">The Daily Hoosier</a>). {c.team} went from down <B>{-c.margin_at_foul}</B> to down <B>{-c.margin_at_half}</B> at the half and lost by <B>{-c.final_margin}</B>. He finished the game with <B>{c.final_fouls}</B> fouls.
            </p>
            <h3>One game is one game</h3>
            <p>That season {c.team} played a two-foul starter on before halftime in <B>{c.team_played_on}</B> of <B>{c.team_events}</B> cases. There are no substitution records for <B>{yr(cardSeason)}</B>, so a starter counts as sat when no play names him between the foul and halftime. None names {last}, so the count has him as sat and misses his last minutes of the half. The model cannot say this game would have gone another way.</p>
          </div>
        </details>

        <details>
          <summary>Third foul before halftime, by foul-rate group and minutes played</summary>
          <div>
            <p>How to read it: a starter in the middle group who plays {tf.minutes[3]} more minutes with two fouls gets a third {in100(tf.test.by_group[1].points[3].fitted)} times in 100. Groups are cut by fouls per 40 minutes. The large figure is fitted on {tf.fit_seasons.map(yr).join(", ")}. Under it is the plan, raised by {Math.round(planning.raise * 100 - 100)}%, then what happened in the next two seasons.</p>
            <table data-testid="minutes-table">
              <thead>
                <tr><th className="cap">He plays</th>{tf.fit.by_group.map((f, i) => <th key={f.group} className="cap">{cap(f.group)}<span className="rng">{cutText[i]} fouls</span></th>)}</tr>
              </thead>
              <tbody>
                {tf.minutes.map((m, i) => (
                  <tr key={m}>
                    <td>{m} more min</td>
                    {tf.test.by_group.map((x, k) => { const p = x.points[i]; return (
                      <td key={x.group}><N>{pc(p.fitted)}</N><span className="rng"><b>plan {pc(planning.by_group[k].chance[i])}</b></span><span className="rng">2025-26: {pc(p.actual)}</span><span className="rng">2026-27: {pc(pt.by_group[k].points[i].actual)}</span></td>
                    ); })}
                  </tr>
                ))}
                <tr className="sum">
                  <td>1 in 5 after</td>
                  {tf.fit.by_group.map((f, k) => <td key={f.group}><b>{halves(f.minutes_to_1_in_5)} min</b><span className="rng">plan {planning.by_group[k].minutes_to_1_in_5.toFixed(1)} min</span></td>)}
                </tr>
              </tbody>
            </table>
            <p className="small">
              The fit is one rate per group: third fouls per minute on the floor with two fouls, from <B>{num(tf.fit.n)}</B> starters, <B>{num(tf.fit.thirds)}</B> third fouls and <B>{num(tf.games_with_subs)}</B> games in {tf.fit_seasons.map(yr).join(", ")} with substitution records. Bench time does not count. The chance after so many minutes follows from the rate. Starters who stayed on and starters who sat and came back foul at about the same rate: <B>{tf.by_stay.stayed_on.toFixed(1)}</B> and <B>{tf.by_stay.came_back.toFixed(1)}</B> per 40 minutes.
            </p>
            <p className="small">
              Tested on <B>{num(tf.test.n)}</B> starters in {yr(tf.test_season)}, where the real figure is a Kaplan-Meier curve: each starter counts until his third foul, or until he came out for good or the half ended. On average the group&apos;s figure misses the real one by <B>{(tf.test.gap_group * 100).toFixed(1)}</B> in 100. One rate for everyone misses by <B>{(tf.test.gap_one_rate * 100).toFixed(1)}</B>. The real figure was the higher one at <B>{higher.length}</B> of the <B>{spots.length}</B> points in the table. By 10 minutes only {tf.test.by_group.map((x) => num(x.points[4].still_on)).join(", ")} starters were still on the floor that season, so the last row rests on few.
            </p>
            <p className="small">
              Once minutes are counted, how late the second foul came changes little: {tf.by_clock.map((x, i) => <span key={x.label}>{i ? ", " : ""}<B>{x.per_40.toFixed(1)}</B> third fouls per 40 minutes on the floor with {x.label.replace(" in the half", "")}</span>)}. These are starters whose coach left them on or sent them back, so few played long: <B>{tf.by_clock[0].minutes_played.toFixed(1)}</B> minutes on average when <B>{tf.by_clock[0].minutes_left.toFixed(1)}</B> were left.
            </p>
          </div>
        </details>

        <details>
          <summary>Points from playing on: the simple count and the corrected one</summary>
          <div>
            <div className="pair">
              <div><span className="cap">Simple comparison (biased)</span><N>{pts(all.naive)}</N><span className="small"><Rng lo={all.naive_lo} hi={all.naive_hi} /></span></div>
              <div><span className="cap">Coach habit model</span><N>{pts(all.effect)}</N><span className="small"><Rng lo={all.lo} hi={all.hi} /></span></div>
            </div>
            <p>Coaches choose who to trust with two fouls, so comparing players who sat with players who played is biased. This model compares coaches instead: how often a coach played two-foul starters on in his other games that season. Every second foul from the game itself is left out, and the team needs five other games with one. Points are the change in margin from the second foul to halftime.</p>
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
                  <td>All, {yr(train[0])} to {yr(train[train.length - 1])}</td>
                  <td><N>{pts(all.effect)}</N><span className="rng"><Rng lo={all.lo} hi={all.hi} /></span></td>
                  <td><N>{pts(all.naive)}</N><span className="rng"><Rng lo={all.naive_lo} hi={all.naive_hi} /></span></td>
                </tr>
                <tr>
                  <td>{yr(bt.season)} alone, fitted again</td>
                  <td><N>{pts(bt.model.all.effect)}</N><span className="rng"><Rng lo={bt.model.all.lo} hi={bt.model.all.hi} /></span></td>
                  <td><N>{pts(bt.model.all.naive)}</N><span className="rng"><Rng lo={bt.model.all.naive_lo} hi={bt.model.all.naive_hi} /></span></td>
                </tr>
              </tbody>
            </table>
            <p>
              In <B>{yr(bt.season)}</B>, <B>{num(bt.benched)}</B> starters were on the floor for under a minute between the second foul and halftime. <B>{num(bt.benched_three_or_fewer)}</B> of them (<B>{pc(bt.benched_three_or_fewer / bt.benched)}</B>) finished with three fouls or fewer, and <B>{num(bt.benched_fouled_out)}</B> (<B>{pc(bt.benched_fouled_out / bt.benched)}</B>) fouled out. Of the <B>{num(bt.played_on)}</B> who were on for longer, <B>{num(bt.played_on_fouled_out)}</B> (<B>{pc(bt.played_on_fouled_out / bt.played_on)}</B>) fouled out.
            </p>
          </div>
        </details>

        <details id="methods" ref={methods}>
          <summary>Methods and limits</summary>
          <div className="small">
            <p>Check on the method: the same model pointed at the margin before the foul, which playing on cannot cause, gives <B>{pts(model.model.placebo.effect)}</B> (<Rng lo={model.model.placebo.lo} hi={model.model.placebo.hi} />).</p>
            <p>Why the points stop at halftime: run to the final score, the same model says playing on costs <B>{one(bz.final.effect)}</B> points (<B>{one(bz.final.hi)}</B> to <B>{one(bz.final.lo)}</B>). I do not use that. For second fouls in the last {bz.last_minutes} minutes of the half, where there is almost no time left to play on, it still says <B>{one(bz.check_final.effect)}</B> points, so it is picking up something else about those teams. The same check to halftime gives <B>{pts(bz.check_half.effect)}</B> (<Rng lo={bz.check_half.lo} hi={bz.check_half.hi} />). So the page does not price what a third foul costs in the second half.</p>
            <p>Does the effect change with the clock? Under 5 minutes minus over 10 minutes is <B>{pts(shrink.change)}</B> points (<Rng lo={shrink.lo} hi={shrink.hi} />). That range includes zero.</p>
            <p>The bench board: share of two-foul starters on the floor at each minute mark after their second foul. Each lamp is 1% of those starters. Lit is on the floor. Starters with fewer fouls are counted at the same marks in the same games. <B>{num(of.clean)}</B> starters in {of.seasons.map(yr).join(" and ")}, from games with substitution records. <B>{of.dropped_unclean}</B> more were dropped because their substitution records did not add up. Over the whole stretch they were on the floor for <B>{pc(of.share_of_rest_of_first_half_played)}</B> of the time left before halftime and <B>{pc(of.share_of_second_half_played)}</B> of the second half. Ken Pomeroy&apos;s 2020-21 count was <B>23%</B> of minutes left in the half (<a href={HOOP_VISION} target="_blank" rel="noopener noreferrer">Hoop Vision</a>). Second-half lamps count every starter who had two fouls by halftime. Some have more by then.</p>
            <p>The player board: the hundred lamps show the fitted rate for his foul-rate group and the minutes picked as a count. They are not his own games. Which lamps fall is drawn at random. How many fall is not.</p>
            <p>The player number: his group comes from his fouls per 40 minutes over the whole season picked. The fitted groups used each player&apos;s other games only. For {yr(seasonList[0])} the minutes run through {longDay(through[seasonList[0]])}, and the rates are still the ones fitted on {tf.fit_seasons.map(yr).join(", ")} and checked on {yr(tf.test_season)}. It comes from starters whose coach let them play, so a player he would not trust with two fouls may do worse.</p>
            <p>Limits: for seasons before <B>2024-25</B> a starter counts as played if he is named in any play between his second foul and halftime. That rule agrees with substitution records <B>{pc(of.proxy_agreement)}</B> of the time. Coach habit may still be tied to things the model does not see, such as bench depth. The tool does not measure how much a team loses with the backup on the floor. That needs all five players on the floor for each team. Men&apos;s games only. First half only.</p>
            <p>Data: {model.source}. Seasons {model.seasons.map(yr).join(", ")}. The picker also reads {yr(seasonList[0])} box scores.</p>
          </div>
        </details>
        <footer className="foot">
          <span>Two Fouls.</span> <a href="#methods" onClick={openMethods}>Methods and limits</a>{" "}
          <a href={REPO} target="_blank" rel="noopener noreferrer">Code: github.com/anudeep-bonagiri/two-fouls</a>
        </footer>
      </div>
    </main>
  );
}
