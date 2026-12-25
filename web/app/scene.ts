// The cabinet's moving parts: dark lamps that fall out of their sockets into the bench tray, and chair six.
// Sockets are DOM elements. This file flips their data-on flag and owns the bodies drawn on the canvas.
import type Matter from "matter-js";

type M = typeof Matter;
export type ChairPose = "open" | "shut" | "rock" | "towel";
export type Els = { cab: HTMLElement; canvas: HTMLCanvasElement; lamps: HTMLElement[]; tray: HTMLElement; horn: HTMLElement };
type Opts = { delay?: number; step?: number; kick?: boolean };

const PAPER = "#F2591C", INK = "#1B1410";
const STEP = 1000 / 60;

export class Scene {
  onCount: (dark: number) => void = () => {};
  onTick: (v: number) => void = () => {};
  private M: M | null = null;
  private engine: Matter.Engine | null = null;
  private bodies: Matter.Body[] = [];
  private fixed: Matter.Body[] = [];
  private chairBody: Matter.Body | null = null;
  private cur = new Uint8Array(100);
  private queue: { at: number; i: number }[] = [];
  private sock: { x: number; y: number }[] = [];
  private r = 10;
  private g = { W: 0, H: 0, top: 0, floor: 0, hx: 0, hy: 0, hr: 48, cx: 0, cs: 72 };
  private raf = 0;
  private last = 0;
  private acc = 0;
  private seen = true;
  private chair: { pose: ChairPose; t0: number } = { pose: "open", t0: -1e9 };
  private hopAt = 0;
  private lean = 0;
  private ro: ResizeObserver;
  private io: IntersectionObserver;
  private off: (() => void)[] = [];

  constructor(private el: Els, private still: boolean) {
    this.measure();
    this.ro = new ResizeObserver(() => { this.measure(); if (this.still) this.settle(); });
    this.ro.observe(el.cab);
    this.io = new IntersectionObserver(([e]) => { this.seen = e.isIntersecting; if (this.seen) this.run(); });
    this.io.observe(el.cab);
    const on = <K extends keyof HTMLElementEventMap>(t: HTMLElement | Window, k: K | "deviceorientation", f: (e: never) => void) => {
      t.addEventListener(k, f as EventListener, { passive: true });
      this.off.push(() => t.removeEventListener(k, f as EventListener));
    };
    on(el.cab, "pointermove", (e: PointerEvent) => { if (e.pointerType === "mouse") this.lean = (e.clientX / innerWidth - 0.5) * 0.7; });
    on(el.cab, "pointerleave", () => { this.lean = 0; });
    on(window, "deviceorientation", (e: DeviceOrientationEvent) => { if (e.gamma != null) this.lean = Math.max(-1, Math.min(1, e.gamma / 40)) * 0.8; });
    on(el.tray, "pointerdown", (e: PointerEvent) => {
      // iPhones only report tilt after a tap asks for it.
      const ask = (window.DeviceOrientationEvent as unknown as { requestPermission?: () => Promise<string> } | undefined)?.requestPermission;
      if (ask && e.pointerType === "touch") ask.call(window.DeviceOrientationEvent).catch(() => {});
      const b = el.canvas.getBoundingClientRect();
      this.poke(e.clientX - b.left, e.clientY - b.top);
    });
    this.run();
  }

  destroy() {
    cancelAnimationFrame(this.raf);
    this.ro.disconnect();
    this.io.disconnect();
    this.off.forEach((f) => f());
  }

  // The physics library loads after the page is up. Lamps already dark get their bodies then.
  attach(m: M) {
    this.M = m;
    this.engine = m.Engine.create({ gravity: { x: 0, y: 1.35, scale: 0.001 } });
    m.Events.on(this.engine, "collisionStart", (e) => {
      let v = 0;
      for (const p of e.pairs) v = Math.max(v, p.bodyA.isStatic ? p.bodyB.speed : p.bodyB.isStatic ? p.bodyA.speed : 0);
      if (v > 3) this.onTick(Math.min(1, v / 14));
    });
    this.walls();
    for (let i = 0; i < 100; i++) if (this.cur[i]) this.spawn(i);
    if (this.still) this.settle();
  }

  measure() {
    const { cab, canvas, lamps, tray, horn } = this.el;
    const W = cab.clientWidth, H = cab.clientHeight;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
    const o = canvas.getBoundingClientRect();
    let d = 30;
    this.sock = lamps.map((l) => { const b = l.getBoundingClientRect(); d = Math.min(b.width, b.height); return { x: b.left - o.left + b.width / 2, y: b.top - o.top + b.height / 2 }; });
    const t = tray.getBoundingClientRect(), h = horn.getBoundingClientRect();
    const cs = W < 700 ? 72 : 96;
    this.g = { W, H, top: t.top - o.top, floor: t.bottom - o.top, hx: h.left - o.left + h.width / 2, hy: h.top - o.top + h.height / 2, hr: h.width / 2, cx: W - cs - Math.max(14, W * 0.05), cs };
    // Lamps are sized so the full heap of 77 fills about half the tray and never climbs out of it.
    const r = Math.max(7, Math.min(22, d * 0.5, Math.sqrt((W * t.height * 0.5) / (77 * Math.PI))));
    if (this.M && r !== this.r) for (const b of this.bodies) this.M.Body.scale(b, r / this.r, r / this.r);
    this.r = r;
    this.walls();
    if (this.M) for (const b of this.bodies) {
      if (b.position.y > this.g.floor - r || b.position.x < r || b.position.x > W - r) {
        this.M.Body.setPosition(b, { x: r + Math.random() * (W - 2 * r), y: this.g.floor - r - Math.random() * 60 });
        this.M.Body.setVelocity(b, { x: 0, y: 0 });
      }
    }
  }

  private walls() {
    const m = this.M, e = this.engine;
    if (!m || !e) return;
    const { W, H, floor, hx, hy, hr } = this.g;
    m.Composite.remove(e.world, this.fixed);
    const s = { isStatic: true, friction: 0.3 };
    this.fixed = [
      m.Bodies.rectangle(W / 2, floor + 40, W + 200, 80, s),
      m.Bodies.rectangle(-40, H / 2, 80, H * 3, s),
      m.Bodies.rectangle(W + 40, H / 2, 80, H * 3, s),
      m.Bodies.circle(hx, hy, hr + 2, s),
    ];
    m.Composite.add(e.world, this.fixed);
    this.seat();
  }

  // Chair six is a fixed body: standing, lamps pile against it. Folded, it lies flat on the tray floor.
  private seat() {
    const m = this.M, e = this.engine;
    if (!m || !e) return;
    if (this.chairBody) m.Composite.remove(e.world, this.chairBody);
    const { cx, cs, floor } = this.g, k = cs / 64;
    this.chairBody = this.chair.pose === "shut"
      ? m.Bodies.rectangle(cx - 17 * k, floor - 20 * k, 54 * k, 36 * k, { isStatic: true })
      : m.Bodies.rectangle(cx + 31 * k, floor - 27 * k, 42 * k, 54 * k, { isStatic: true });
    m.Composite.add(e.world, this.chairBody);
  }

  setChair(pose: ChairPose) {
    if (pose === this.chair.pose) return;
    this.chair = { pose, t0: this.still ? -1e9 : performance.now() };
    this.seat();
    if (this.still) this.draw(performance.now());
  }

  // Bring the board to this set of dark sockets. Lamps that light do so now. Lamps that go dark fall, one per step.
  setTarget(mask: ArrayLike<number>, { delay = 0, step = 0, kick = false }: Opts = {}) {
    this.queue.length = 0;
    const now = performance.now(), todo: number[] = [];
    for (let i = 0; i < 100; i++) {
      if (!mask[i] && this.cur[i]) this.light(i);
      else if (mask[i] && !this.cur[i]) todo.push(i);
    }
    for (let i = todo.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [todo[i], todo[j]] = [todo[j], todo[i]]; }
    const slow = !this.still && this.seen && delay + step > 0;
    todo.forEach((i, n) => (slow ? this.queue.push({ at: now + delay + step * n, i }) : this.darken(i)));
    if (kick) this.kick();
    this.report();
    if (this.still) this.settle();
  }

  // Every socket lit in one frame, then the given ones fall.
  reload(mask: ArrayLike<number>, opts: Opts) {
    this.setTarget(new Uint8Array(100));
    this.setTarget(mask, opts);
  }

  private report() { let n = 0; for (let i = 0; i < 100; i++) n += this.cur[i]; this.onCount(n); return n; }

  private light(i: number) {
    this.cur[i] = 0;
    this.el.lamps[i].dataset.on = "true";
    const b = this.bodies.splice(Math.floor(Math.random() * this.bodies.length), 1)[0];
    if (b && this.M && this.engine) this.M.Composite.remove(this.engine.world, b);
  }

  private darken(i: number) {
    this.cur[i] = 1;
    this.el.lamps[i].dataset.on = "false";
    this.spawn(i);
  }

  private spawn(i: number) {
    const m = this.M, e = this.engine, p = this.sock[i];
    if (!m || !e || !p) return;
    const b = m.Bodies.circle(p.x, p.y, this.r, { restitution: 0.36, friction: 0.05, frictionAir: 0.006, density: 0.002 });
    m.Body.setVelocity(b, { x: (Math.random() - 0.5) * 1.6, y: 0.5 });
    m.Body.setAngularVelocity(b, (Math.random() - 0.5) * 0.3);
    this.bodies.push(b);
    m.Composite.add(e.world, b);
  }

  // The horn's shock: whatever is still in the tray jumps and lands.
  kick() {
    if (!this.M || this.still) return;
    for (const b of this.bodies) {
      this.M.Body.setVelocity(b, { x: (Math.random() - 0.5) * 5, y: -(4 + Math.random() * 3) });
      this.M.Body.setAngularVelocity(b, (Math.random() - 0.5) * 0.5);
    }
  }

  private poke(x: number, y: number) {
    if (!this.M || this.still) return;
    for (const b of this.bodies) {
      const dx = b.position.x - x, dy = b.position.y - y, d = Math.hypot(dx, dy);
      if (d < 90) this.M.Body.setVelocity(b, { x: (dx / (d || 1)) * 3, y: -(2 + (1 - d / 90) * 4) });
    }
  }

  // Reduced motion: no falling. Run the fall unseen and show where the lamps come to rest.
  private settle() {
    if (this.M && this.engine) for (let i = 0; i < 420; i++) this.M.Engine.update(this.engine, STEP);
    this.draw(performance.now());
  }

  private run() {
    cancelAnimationFrame(this.raf);
    if (this.still) { this.draw(performance.now()); return; }
    this.last = performance.now();
    const loop = (now: number) => {
      if (!this.seen) return;
      this.raf = requestAnimationFrame(loop);
      this.frame(now);
    };
    this.raf = requestAnimationFrame(loop);
  }

  private frame(now: number) {
    if (this.queue.length) {
      let hit = false;
      while (this.queue.length && this.queue[0].at <= now) { this.darken(this.queue.shift()!.i); hit = true; }
      if (hit) this.report();
    }
    const m = this.M, e = this.engine;
    if (m && e) {
      e.gravity.x += (this.lean - e.gravity.x) * 0.08;
      this.acc = Math.min(this.acc + now - this.last, STEP * 3);
      while (this.acc >= STEP) { m.Engine.update(e, STEP); this.acc -= STEP; }
      // The heap never quite rests: now and then one lamp near the top hops and drops back.
      if (now > this.hopAt && !this.queue.length) {
        this.hopAt = now + 1700 + Math.random() * 900;
        let pick: Matter.Body | null = null;
        for (let i = 0; i < 6 && this.bodies.length; i++) {
          const b = this.bodies[Math.floor(Math.random() * this.bodies.length)];
          if (b.speed < 0.3 && (!pick || b.position.y < pick.position.y)) pick = b;
        }
        if (pick) m.Body.setVelocity(pick, { x: (Math.random() - 0.5) * 0.8, y: -2 });
      }
    }
    this.last = now;
    this.draw(now);
  }

  private draw(now: number) {
    const c = this.el.canvas.getContext("2d");
    if (!c) return;
    const dpr = this.el.canvas.width / (this.g.W || 1);
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, this.g.W, this.g.H);
    // A lamp drops through the cabinet and is seen only in the tray. Nothing is ever drawn over the sockets or the lettering.
    c.save();
    c.beginPath();
    c.rect(0, this.g.top, this.g.W, this.g.floor - this.g.top);
    c.clip();
    this.drawChair(c, now);
    c.lineWidth = 1.5;
    c.strokeStyle = PAPER;
    c.fillStyle = INK;
    for (const b of this.bodies) {
      const { x, y } = b.position, r = this.r, a = b.angle;
      c.beginPath();
      c.arc(x, y, r - 0.75, 0, 6.2832);
      c.fill();
      // The base contact of the bulb, so a rolling lamp is seen to roll.
      c.moveTo(x + Math.cos(a) * r * 0.3, y + Math.sin(a) * r * 0.3);
      c.lineTo(x + Math.cos(a) * r * 0.72, y + Math.sin(a) * r * 0.72);
      c.stroke();
    }
    c.restore();
  }

  private drawChair(c: CanvasRenderingContext2D, now: number) {
    const { cx, cs, floor } = this.g, k = cs / 64, t = now - this.chair.t0, pose = this.chair.pose;
    const box = (x: number, y: number, w: number, h: number, r: number, fill = false) => {
      c.beginPath();
      if (c.roundRect) c.roundRect(x, y, w, h, r); else c.rect(x, y, w, h);
      if (fill) c.fill();
      c.stroke();
    };
    const dot = (x: number, y: number) => { c.beginPath(); c.arc(x, y, 1.9, 0, 6.2832); c.fillStyle = PAPER; c.fill(); c.fillStyle = INK; };
    c.save();
    c.translate(cx, floor - 62 * k);
    c.scale(k, k);
    c.lineWidth = 2.4; c.lineCap = "round"; c.lineJoin = "round"; c.strokeStyle = PAPER; c.fillStyle = INK;
    if (pose === "shut") {
      // Snaps shut and tips onto its side around its front foot, with one small bounce.
      const p = Math.min(1, t / 360), a = p < 1 ? -90 * p * p : -90 + 7 * Math.exp(-(t - 360) / 140) * Math.abs(Math.sin((t - 360) / 70));
      c.translate(10, 60); c.rotate((a * Math.PI) / 180); c.translate(-14, -60);
      c.stroke(new Path2D("M14 10 V60 M50 10 V60 M14 53 H50"));
      box(14, 6, 36, 15, 4, true);
      dot(26, 13.5); dot(38, 13.5);
      box(18, 25, 28, 21, 3);
    } else {
      // Too close to call: it balances on its back legs and never lands.
      const a = pose === "rock" ? 9 + (this.still ? 0 : 4 * Math.sin(now / 520)) : 0, seat = pose === "rock" ? 13 : 8;
      c.translate(52, 60); c.rotate((a * Math.PI) / 180); c.translate(-52, -60);
      box(16, 7, 30, 15, 4, true);
      dot(25, 14.5); dot(36, 14.5);
      c.stroke(new Path2D(`M18 22 L16 36 M44 22 L46 36 M14 ${36 + seat} L10 60 M48 ${36 + seat} L52 60 M12.6 54 H49.4`));
      box(11, 36, 40, seat, 3.5, true);
      if (pose === "towel") { c.fillStyle = PAPER; c.fill(new Path2D("M40 4.5 H51 V25 q-2.75 2.4 -5.5 0 t-5.5 0 Z")); }
    }
    c.restore();
  }
}
