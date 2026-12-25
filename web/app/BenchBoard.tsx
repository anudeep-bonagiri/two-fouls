"use client";

export type Minute = { minute: number; share: number; n: number };
export type Cost = { min_secs: number; max_secs: number; effect: number; lo: number; hi: number; proven: boolean };

const one = (v: number) => Math.abs(v).toFixed(1);

const GAP = 8;

export default function BenchBoard({ data, costs, m, onMinute }: { data: Minute[]; costs: Cost[]; m: number; onMinute: (m: number) => void }) {
  const first = data[0].minute;
  const last = data[data.length - 1].minute;
  const row = data.find((r) => r.minute === m)!;
  const lit = Math.round(row.share * 100);
  const half = m < 20 ? 1 : 2;
  const nth = half === 1 ? "1st" : "2nd";
  const mins = (half === 1 ? 20 : 40) - m;
  const clock = `${mins}:00`;
  // The strip leaves a gap of GAP empty steps at halftime, so the handle never sits on the halftime mark.
  const pos = (v: number) => (v < 20 ? v : v + GAP);
  const at = (v: number) => `${((v - first) / (last + GAP - first)) * 100}%`;
  const mid = 19.5 + GAP / 2;
  const fromPos = (v: number) => (v < 20 ? v : v >= 20 + GAP ? v - GAP : v < mid ? 19 : 20);
  const step = (d: number) => onMinute(Math.min(last, Math.max(first, m + d)));
  // The points model covers a second foul in the first half only, in three clock bands.
  const cost = half === 1 ? costs.find((c) => mins * 60 >= c.min_secs && mins * 60 < c.max_secs) : undefined;
  const lost = cost ? cost.effect < 0 : true;
  const range = cost ? (cost.hi <= 0 ? `${one(cost.hi)} to ${one(cost.lo)}` : cost.lo >= 0 ? `${one(cost.lo)} to ${one(cost.hi)}` : `from ${one(cost.lo)} lost to ${one(cost.hi)} gained`) : "";

  return (
    <div className="stage">
      <div className="readout" aria-hidden="true">
        <div><span className="cap">Left in <br />{nth} half</span><span className="n">{mins}<span className="pt co">:</span>00</span></div>
        <div><span className="cap">Starters <br />on floor</span><span className="n">{lit}%</span></div>
        <div>
          <span className="cap">Points {lost ? "lost" : "gained"} <br />playing on</span>
          {cost ? <span className="n">{one(cost.effect).split(".")[0]}<span className="pt">.</span>{one(cost.effect).split(".")[1]}</span> : <span className="n off">--</span>}
        </div>
      </div>
      <div className="well">
        <svg viewBox="0 0 400 100" role="img" aria-label={`${lit} of 100 lamps lit. ${clock} left in the ${nth} half.`}>
          {/* Lamps fill column by column from the left, so the lit block reads as a bar. */}
          {Array.from({ length: 100 }, (_, i) => (
            <circle key={i} cx={10 + 20 * (i % 20)} cy={10 + 20 * Math.floor(i / 20)} r={7.6} fill={(i % 20) * 5 + Math.floor(i / 20) < lit ? "var(--amber)" : "var(--unlit)"} />
          ))}
        </svg>
      </div>
      <p className="lampnote">
        Each lamp is 1% of starters with two fouls. Lit is on the floor, dark is sitting. {row.n.toLocaleString("en-US")} starters this minute.
      </p>
      <div className="strip">
        <div className="ticks">
          {data.map((r) => <i key={r.minute} style={{ left: at(pos(r.minute)) }} />)}
          <i className="half" style={{ left: at(mid) }} />
        </div>
        <input
          type="range" min={first} max={last + GAP} step={1} value={pos(m)}
          onChange={(e) => onMinute(fromPos(+e.target.value))}
          onKeyDown={(e) => {
            const d = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0;
            if (d) { e.preventDefault(); step(d); }
          }}
          aria-label="Game clock, one step per minute"
          aria-valuetext={`${clock} left in the ${nth} half, ${lit}% of two-foul starters on the floor`}
        />
      </div>
      <div className="halves cap" aria-hidden="true">
        <span style={{ left: 0 }}>1st half</span>
        <span className="mid" style={{ left: at(mid) }}>Halftime</span>
        <span style={{ right: 0 }}>2nd half</span>
      </div>
      <p className="hint">{half === 1 ? "Drag past halftime to watch them come back." : "Drag back before halftime to watch them sit."}</p>
      <div className="take" aria-live="polite">
        {half === 1 ? (
          <>
            <p>With {clock} left in the 1st half, <b>{100 - lit}%</b> of two-foul starters are sitting.</p>
            {cost && cost.proven && <p className="then">A starter who picks up his second foul here and plays on {lost ? "costs" : "gains"} his team <b>{one(cost.effect)}&nbsp;points</b> by halftime <span className="nb">({range})</span>.</p>}
            {cost && !cost.proven && <p className="then">A starter who picks up his second foul here and plays on: no proven cost. The estimate is <b>{one(cost.effect)}&nbsp;points</b> {lost ? "lost" : "gained"} by halftime ({range}).</p>}
          </>
        ) : (
          <>
            <p>With {clock} left in the 2nd half, <b>{lit}%</b> of two-foul starters are on the floor.</p>
            <p className="then">They still have two fouls. Only the half changed. The points estimate covers first-half calls only.</p>
          </>
        )}
      </div>
    </div>
  );
}
