"use client";
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { Scene, type ChairPose } from "./scene";
import { horn, tick, HORN_MS } from "./horn";

export type Minute = { minute: number; share: number; n: number; fewer: number };
// How the board gets to its next state: the opening fall, the horn, a drag of the clock, or one player's hundred halves.
export type Move = "intro" | "horn" | "scrub" | "player";
const GAP = 8;

// The live count of dark lamps, kept outside React so a falling lamp redraws two digits and nothing else.
function useCount(first: number) {
  const ref = useRef<{ n: number; subs: Set<() => void>; set: (n: number) => void } | null>(null);
  if (!ref.current) {
    const s = { n: first, subs: new Set<() => void>(), set: (n: number) => { if (n !== s.n) { s.n = n; s.subs.forEach((f) => f()); } } };
    ref.current = s;
  }
  return ref.current;
}
function Count({ store, first }: { store: ReturnType<typeof useCount>; first: number }) {
  const n = useSyncExternalStore((f) => { store.subs.add(f); return () => store.subs.delete(f); }, () => store.n, () => first);
  return <span className="n">{n}</span>;
}

type Props = {
  data: Minute[]; minute: number; mode: "bench" | "player"; mask: Uint8Array; move: React.RefObject<Move>;
  chair: ChairPose; lit: number; dark: number; after: number; before: number; name: string; mins: number; clock: [string, string]; line: React.ReactNode; sub: React.ReactNode;
  sound: boolean; onSound: () => void; onHorn: () => void; onMinute: (m: number) => void; onMethods: () => void;
};

export default function Cabinet(p: Props) {
  const cab = useRef<HTMLElement>(null), canvas = useRef<HTMLCanvasElement>(null), field = useRef<HTMLDivElement>(null), tray = useRef<HTMLDivElement>(null), key = useRef<HTMLButtonElement>(null);
  const scene = useRef<Scene | null>(null), latest = useRef(p.mask);
  const [shake, setShake] = useState(0);
  const dark0 = p.dark;
  const store = useCount(dark0);
  const soundRef = useRef(p.sound);
  soundRef.current = p.sound;

  useEffect(() => {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const s = new Scene({ cab: cab.current!, canvas: canvas.current!, lamps: Array.from(field.current!.children) as HTMLElement[], tray: tray.current!, horn: key.current! }, still);
    scene.current = s;
    s.onCount = store.set;
    s.onTick = (v) => { if (soundRef.current) tick(v); };
    // Beat one: all hundred lit, then the sitting starters fall out. It waits for the physics code, but not for long.
    let done = false;
    const open = () => { if (done) return; done = true; s.measure(); s.setTarget(latest.current, { delay: 300, step: 450 / 77 }); };
    import("matter-js").then((m) => { s.attach(m.default ?? m); open(); }, open);
    const late = setTimeout(open, 1500);
    return () => { clearTimeout(late); s.destroy(); scene.current = null; };
  }, [store]);

  useLayoutEffect(() => {
    latest.current = p.mask;
    const s = scene.current;
    if (!s) return;
    s.measure();
    const how = p.move.current;
    if (how === "player") s.reload(p.mask, { delay: 350, step: 60 });
    else s.setTarget(p.mask, { kick: how === "horn" });
  }, [p.mask, p.move]);
  useLayoutEffect(() => { scene.current?.setChair(p.chair); }, [p.chair]);

  const press = () => {
    if (p.sound) horn();
    setShake((n) => n + 1);
    p.onHorn();
  };
  useEffect(() => { if (!shake) return; const t = setTimeout(() => setShake(0), HORN_MS); return () => clearTimeout(t); }, [shake]);

  const first = p.data[0].minute, last = p.data[p.data.length - 1].minute;
  const half = p.minute < 20 ? 1 : 2, nth = half === 1 ? "1st" : "2nd";
  // The strip leaves a gap of GAP empty steps at halftime, so the handle never sits on the halftime mark.
  const pos = (v: number) => (v < 20 ? v : v + GAP);
  const at = (v: number) => `${((v - first) / (last + GAP - first)) * 100}%`;
  const mid = 19.5 + GAP / 2;
  const fromPos = (v: number) => (v < 20 ? v : v >= 20 + GAP ? v - GAP : v < mid ? 19 : 20);
  const step = (d: number) => p.onMinute(Math.min(last, Math.max(first, p.minute + d)));
  const bench = p.mode === "bench";
  const [big, small] = p.clock;

  return (
    <section ref={cab} className={`cab${bench ? "" : " player"}${shake ? " shake" : ""}`} data-testid="board" data-mode={p.mode}>
      <header className="sign">
        <div className="say">
          <h2>
            {/* The bench figure is the file's number from the first frame. Only a player's own count ticks as his lamps fall. */}
            {bench
              ? p.minute === 20
                ? <>Two fouls: <span className="n">{100 - p.before}</span> in <span className="n">100</span> sat. Now <span className="n">{p.after}</span> play.</>
                : <>Two fouls: <span className="n">{half === 1 ? p.dark : p.lit}</span> in <span className="n">100</span> {half === 1 ? "are sitting." : "play."}</>
              : <><span className="who">{p.name},</span> {p.mins} more minutes: <Count store={store} first={dark0} /> in <span className="n">100</span> get a third foul.</>}
            <span className="sr">{` ${p.before}%, then ${p.after}%.`}</span>
          </h2>
          {p.sub && <p className="sub"><span>{p.sub}</span></p>}
        </div>
        <div className="side">
          <button className="snd" onClick={p.onSound}>{`Horn sound: ${p.sound ? "on" : "off"}`}</button>
          <p className="clock"><span className="n">{big.split(":").map((x, i) => (i ? [<span key="c" className="co">:</span>, x] : x))}</span> <span className="cl">{small}</span></p>
        </div>
      </header>

      <p className="key">
        <span><i className="on" />{bench ? "Playing" : "No third foul"}</span>
        <span><i />{bench ? "Sitting" : "Third foul"}</span>
      </p>

      <div ref={field} className="field" role="img" aria-label={bench ? `${p.lit} of 100 lamps lit. ${big} left in the ${nth} half.` : `100 starters with a foul rate like ${p.name}, playing ${p.mins} more minutes. ${p.dark} dark lamps are a third foul before halftime.`}>
        {Array.from({ length: 100 }, (_, i) => <i key={i} data-testid="lamp" data-on="true" suppressHydrationWarning />)}
      </div>

      <p className="line"><span>{p.line}</span></p>
      <p className="sr" aria-live="polite"><span data-testid="lit">{`${p.lit}%`}</span> lit</p>

      <div className="lip">
        <button ref={key} className="horn" onClick={press} aria-label={bench && half === 1 ? "Horn. Ends the first half." : bench ? "Horn. Loads one player." : "Horn. Drops the lamps again."}>{bench && half === 1 ? <span className="two">Halftime<br />horn</span> : <span>Horn</span>}</button>
        {/* One fallen lamp in the tray per dark socket, so the tray says its own count. */}
        {bench && <span className="tag">{`Bench: ${p.dark}`}</span>}
        <span className="cue" aria-hidden="true">{bench && half === 1 ? "Press" : bench ? "Press again" : "Run it again"}</span>
      </div>
      <div ref={tray} className="tray">
        {bench && half === 2 && <p className="back"><span className="n">{p.lit}</span> in 100 on the floor</p>}
      </div>

      <div className="under">
        <a href="#methods" onClick={p.onMethods}>Methods</a>
        <div className="strip">
          <div className="ticks" aria-hidden="true">
            {p.data.map((r) => <i key={r.minute} style={{ left: at(pos(r.minute)) }} />)}
            <i className="half" style={{ left: at(mid) }} />
            <span className="how">Drag the clock</span>
            <span className="ht" style={{ left: at(mid) }}>Halftime</span>
          </div>
          <input
            data-testid="clock-strip" type="range" min={first} max={last + GAP} step={1} value={pos(p.minute)}
            onChange={(e) => p.onMinute(fromPos(+e.target.value))}
            onKeyDown={(e) => {
              const d = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0;
              if (d) { e.preventDefault(); step(d); }
            }}
            aria-label="Game clock, one step per minute"
            aria-valuetext={`${(half === 1 ? 20 : 40) - p.minute}:00 left in the ${nth} half, ${p.lit}% of two-foul starters on the floor`}
          />
        </div>
      </div>
      <canvas ref={canvas} aria-hidden="true" />
    </section>
  );
}
