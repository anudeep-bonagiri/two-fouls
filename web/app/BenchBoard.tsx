"use client";
import Chair from "./Chair";

export type Minute = { minute: number; share: number; n: number };

// Lamps light in one fixed shuffled order, so the same lamps stay lit as the count moves.
const ORDER = (() => {
  let s = 2;
  const rnd = () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const a = Array.from({ length: 100 }, (_, i) => i);
  for (let i = 99; i > 0; i--) {
    const j = Math.floor(rnd() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  const rank = new Array<number>(100);
  a.forEach((lamp, k) => (rank[lamp] = k));
  return rank;
})();

export default function BenchBoard({ data, m, onMinute, onMethods }: { data: Minute[]; m: number; onMinute: (m: number) => void; onMethods: () => void }) {
  const first = data[0].minute;
  const last = data[data.length - 1].minute;
  const row = data.find((r) => r.minute === m)!;
  const lit = Math.round(row.share * 100);
  const half = m < 20 ? 1 : 2;
  const clock = `${(half === 1 ? 20 : 40) - m}:00`;
  const at = (v: number) => `${((v - first) / (last - first)) * 100}%`;

  return (
    <div className="stage">
      <div className="readout" aria-hidden="true">
        <div><span className="cap">Half</span><span className="n">{half}</span></div>
        <div><span className="cap">Clock</span><span className="n">{clock.split(":")[0]}<span className="pt co">:</span>00</span></div>
        <div><span className="cap">On floor</span><span className="n">{lit}%</span></div>
      </div>
      <div className="well">
        <svg viewBox="0 0 400 100" role="img" aria-label={`${lit} of 100 lamps lit. Half ${half}, ${clock} on the clock.`}>
          {ORDER.map((rank, i) => (
            <circle key={i} cx={10 + 20 * (i % 20)} cy={10 + 20 * Math.floor(i / 20)} r={7.6} fill={rank < lit ? "var(--amber)" : "var(--unlit)"} />
          ))}
        </svg>
      </div>
      <p className="lampnote">
        Each lamp is 1% of starters with two fouls. Lit means on the floor. This minute counts {row.n.toLocaleString("en-US")} starters.
      </p>
      <div className="strip">
        <div className="ticks">
          {data.map((r) => <i key={r.minute} style={{ left: at(r.minute) }} />)}
          <i className="half" style={{ left: at(19.5) }} />
        </div>
        <input
          type="range" min={first} max={last} step={1} value={m}
          onChange={(e) => onMinute(+e.target.value)}
          aria-label="Game clock, one step per minute"
          aria-valuetext={`Half ${half}, ${clock} left, ${lit}% of two-foul starters on the floor`}
        />
      </div>
      <div className="halves cap" aria-hidden="true">
        <span style={{ left: 0 }}>1st half</span>
        <span className="mid" style={{ left: at(19.5) }}>Halftime</span>
        <span style={{ right: 0 }}>2nd half</span>
      </div>
      <p className="hint">Drag past halftime</p>
      <div className="foot">
        <div>
          <p className="links">Two Fouls. <a href="#methods" onClick={onMethods}>Methods and limits</a></p>
        </div>
        <Chair pose={half === 1 ? "sit" : "shut"} size={64} />
      </div>
    </div>
  );
}
