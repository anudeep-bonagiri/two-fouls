// The horn: two detuned sawtooth tones that stop dead. Nothing makes a sound before the first press.
let ctx: AudioContext | null = null;
let lastTick = 0;

export const HORN_MS = 1100;

export function horn() {
  const A = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!A) return;
  ctx ??= new A();
  void ctx.resume();
  const t = ctx.currentTime, out = ctx.createGain(), low = ctx.createBiquadFilter();
  out.gain.value = 0.17;
  low.type = "lowpass";
  low.frequency.value = 2400;
  low.connect(out).connect(ctx.destination);
  for (const hz of [226, 241, 452]) {
    const o = ctx.createOscillator();
    o.type = "sawtooth";
    o.frequency.value = hz;
    o.connect(low);
    o.start(t);
    o.stop(t + HORN_MS / 1000);
  }
}

// A lamp landing in the tray. Silent until the horn has been pressed once.
export function tick(v: number) {
  if (!ctx || ctx.state !== "running") return;
  const t = ctx.currentTime;
  if (t - lastTick < 0.035) return;
  lastTick = t;
  const o = ctx.createOscillator(), g = ctx.createGain();
  o.type = "square";
  o.frequency.setValueAtTime(900 + Math.random() * 500, t);
  o.frequency.exponentialRampToValueAtTime(240, t + 0.04);
  g.gain.setValueAtTime(0.05 * v + 0.015, t);
  g.gain.exponentialRampToValueAtTime(0.0008, t + 0.05);
  o.connect(g).connect(ctx.destination);
  o.start(t);
  o.stop(t + 0.06);
}
