"use client";
import planning from "../data/planning.json";

// The answer a coach can use: how long his player can stay on at the risk he picks, and what sitting gave up.
// Rates are the planning rates: the fitted ones raised by one share, learned on 2025-26 and scored once on 2026-27.
export const RISKS = planning.risks;
export const LEFT = Array.from({ length: 38 }, (_, i) => (39 - i) * 30); // 19:30 down to 1:00
const in100 = (v: number) => Math.round(v * 100);
const num = (v: number) => v.toLocaleString("en-US");
const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const Lamps = ({ s }: { s: number }) => <span className="n">{Math.floor(s / 60)}<span className="co">:</span>{String(s % 60).padStart(2, "0")}</span>;

export type Risk = (typeof RISKS)[number];

// Seconds he can play: rounded down to the half minute, never more than what is left.
export function budgetFor(group: number, risk: number, left: number) {
  const rate = planning.by_group[group].per_40;
  const minutes = (-Math.log(1 - risk) / rate) * 40;
  const all = minutes * 60 >= left;
  return { all, secs: all ? left : Math.floor(minutes * 2) * 30, chance: 1 - Math.exp((-rate * left) / 2400) };
}

// The address holds the pick, so these links open their section without changing it.
const open = (e: React.MouseEvent<HTMLAnchorElement>) => {
  const to = document.querySelector(e.currentTarget.hash);
  if (!to) return;
  e.preventDefault();
  if (to instanceof HTMLDetailsElement) to.open = true;
  to.scrollIntoView();
};

type Props = { name: string; group: number; left: number; risk: number; call: string; pickers: React.ReactNode };

export default function Answer({ name, group, left, risk, call, pickers }: Props) {
  const b = budgetFor(group, risk, left);
  const i = RISKS.indexOf(risk);
  const real = planning.test.risk_check[i].by_group[group];
  const sit = planning.sitting.bands.find((x) => left >= x.min_secs && left < x.max_secs)!;
  const prize = planning.prize.by_risk[i];
  const lamps = left / 30, lit = b.secs / 30;
  return (
    <section className="answer" data-testid="answer" data-secs={b.secs} data-all={b.all}>
      <p className="cap">Two Fouls. Men&rsquo;s college basketball</p>
      <h1>
        <span className="who">{name} has two fouls.</span>{" "}
        {b.all ? <>Play him all <Lamps s={left} /> to halftime.</> : <>Give him up to <Lamps s={b.secs} /> more before halftime.</>}
      </h1>
      <p className="lead" data-testid="answer-risk">
        {b.all
          ? <>Even playing every second left, plan on <b>{in100(b.chance)} in 100</b> getting a third foul.</>
          : <>Plan: under <b>{in100(risk)} in 100</b> starters like him get a third foul by then. In 2026-27 it was <b>{in100(real.real)}</b>{real.lo > risk ? ", so lean shorter" : ""}.</>}
      </p>
      <div className="mins" role="img" aria-label={`${clock(left)} left in the half. He can play ${clock(b.secs)} of it.`}>
        {Array.from({ length: lamps }, (_, k) => <i key={k} data-on={k < lit} />)}
      </div>
      <p className="key"><span><i className="on" />He can play</span>{!b.all && <span><i />Past your risk</span>}<span>30 sec each</span></p>
      <div className="pick five">{pickers}</div>
      <div className="facts">
        <div data-testid="sit-cost">
          <h2>If he sits to halftime</h2>
          <p>Starters who sat played <b>{sit.minutes_less.toFixed(1)} fewer minutes</b> than those who came back in. Fouled out: <b>{in100(sit.fouled_out_sat)} in 100</b>, against <b>{in100(sit.fouled_out_came_back)}</b>. <a href="#sitting" onClick={open}>How I counted</a></p>
        </div>
        <div data-testid="prize">
          <h2>What stays on the bench</h2>
          <p><b>{num(planning.prize.sat)}</b> starters never came back before halftime in 2025-26. At your {in100(risk)} in 100, <b>{num(prize.whole_half)}</b> of them could have played every second left.</p>
        </div>
        <div>
          <h2>Points by halftime</h2>
          <p><b>{call}.</b> No proven cost or gain from playing him on, across all starters. <a href="#worth" onClick={open}>The range</a></p>
        </div>
      </div>
    </section>
  );
}
