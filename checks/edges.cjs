// edges: what a judge tries next, on a phone 390 px wide.
// Run: BASE_URL=http://localhost:3000 node checks/edges.cjs
// Exits 0 only when the goal is met. Prints one line.
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const BASE = process.env.BASE_URL;

function stop(expected, saw) { console.log(`FAIL edges: expected ${expected}; saw ${saw}`); process.exit(1); }

(async () => {
  if (!BASE) stop('BASE_URL to be set', 'nothing');
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
    const errors = [], away = [];
    page.on('pageerror', (e) => errors.push(String(e.message)));
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    const host = new URL(BASE).host;
    page.on('request', (r) => { const u = new URL(r.url()); if (/^https?:$/.test(u.protocol) && u.host !== host) away.push(u.host); });
    await page.goto(BASE, { waitUntil: 'networkidle', timeout: 30000 });
    const broken = async (when) => { const t = await page.locator('body').innerText(); const m = t.match(/NaN|undefined|Infinity|\bnull\b/); if (m) stop(`no broken value ${when}`, `"${m[0]}"`); };

    // 1. Fits the phone.
    const wide = await page.evaluate(() => document.documentElement.scrollWidth);
    if (wide > 390) stop('no sideways scroll at 390 px', `${wide} px wide`);

    // 2. First phone screen: the answer and every picker, in at most 60 words. The three facts come after the pickers, the board with the clock strip after them.
    const words = await page.evaluate(() => {
      const w = document.createTreeWalker(document.querySelector('.answer'), NodeFilter.SHOW_TEXT); let n = 0, node;
      while ((node = w.nextNode())) {
        const el = node.parentElement; if (!el || !node.textContent.trim() || el.closest('.facts')) continue;
        const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || el.closest('[aria-hidden="true"] svg')) continue;
        const r = document.createRange(); r.selectNodeContents(node); const b = r.getBoundingClientRect();
        if (b.width && b.height && b.top < innerHeight && b.bottom > 0) n += node.textContent.trim().split(/\s+/).length;
      }
      return n;
    });
    if (words > 60) stop('60 words or fewer from the headline to the pickers', `${words} words`);
    for (const [id, what] of [['answer-risk', 'the risk line'], ['a-player', 'the player picker'], ['left', 'the time left'], ['risk', 'the risk he accepts']]) {
      const box = await page.locator(`[data-testid="${id}"]`).first().boundingBox();
      if (!box || box.y + box.height > 844) stop(`${what} on the first phone screen`, box ? `bottom at ${Math.round(box.y + box.height)}` : 'not there');
    }
    const strip = page.locator('[data-testid="clock-strip"]');
    if (!(await strip.count())) stop('the clock strip [data-testid="clock-strip"]', 'none');

    // Every risk and every time left: more risk never gives fewer minutes, and never more than what is left.
    const ans = page.locator('[data-testid="answer"]'), left = page.locator('[data-testid="left"]'), risk = page.locator('[data-testid="risk"]');
    const risks = await risk.evaluate((s) => [...s.options].map((o) => o.value)), lefts = await left.evaluate((s) => [...s.options].map((o) => +o.value));
    for (const l of [lefts[0], 600, 270, 60]) {
      await left.selectOption(String(l)); let last = 0;
      for (const r of risks) {
        await risk.selectOption(r); const secs = +(await ans.getAttribute('data-secs'));
        if (!(secs >= last && secs > 0 && secs <= l && secs % 30 === 0)) stop(`minutes that rise with risk and fit in ${l} seconds`, `${secs} after ${last} at ${r}`);
        last = secs;
      }
    }
    await left.selectOption('930'); await risk.selectOption('0.2');
    await broken('after trying every risk');

    // 3. Drag the clock end to end and back, twice. Same answer both times.
    const lit = async () => { const s = await page.locator('[data-testid="lit"]').first().innerText(); return /(\d+)\s*%/.test(s) ? +RegExp.$1 : NaN; };
    const sweep = async () => {
      const [min, max] = await strip.evaluate((s) => [+s.min, +s.max]); const out = [];
      for (const v of [...Array(max - min + 1).keys()].map((i) => min + i).concat([...Array(max - min + 1).keys()].map((i) => max - i))) {
        await strip.evaluate((s, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(s, String(v)); s.dispatchEvent(new Event('input', { bubbles: true })); s.dispatchEvent(new Event('change', { bubbles: true })); }, v);
        const n = await lit(); if (!(n >= 0 && n <= 100)) stop(`a share from 0 to 100 at strip step ${v}`, n);
        out.push(n);
      }
      await broken('while dragging the clock'); return out.join(',');
    };
    const a = await sweep(), b = await sweep();
    if (a !== b) stop('the same readings on a second drag', 'different readings');
    if (new Set(a.split(',')).size < 5) stop('the board to change as the clock moves', a.slice(0, 60));

    // 4. The picker: nothing picked, every player on a few teams, the same pick twice.
    const team = page.locator('select[data-testid="team"]'), player = page.locator('select[data-testid="player"]');
    if (!(await team.count()) || !(await player.count())) stop('a team picker and a player picker', 'none');
    const answer = async () => (await page.locator('[data-testid="third-chance"]').first().innerText()).replace(/\s+/g, ' ').trim();
    const good = (s) => /\d+ in 100/.test(s) || /not enough/i.test(s);
    const teams = await team.evaluate((s) => [...s.options].map((o) => o.value));
    if (teams.length < 300) stop('300 teams or more to pick from', teams.length);
    let tried = 0;
    for (const t of [teams[1], teams[Math.floor(teams.length / 2)], teams[teams.length - 1], teams[1]]) {
      await team.selectOption(t);
      const first = await answer(); if (!good(first)) stop('an answer, or "not enough minutes", right after picking a team', `"${first}"`);
      const ps = await player.evaluate((s) => [...s.options].map((o) => o.value));
      if (!ps.length) stop('players for every team', `none for team ${t}`);
      for (const p of ps) { await player.selectOption(p); const s = await answer(); if (!good(s)) stop('an answer or "not enough minutes" for every player', `"${s}"`); tried++; }
      await player.selectOption(ps[0]); const one = await answer(); await player.selectOption(ps[ps.length - 1]); await player.selectOption(ps[0]);
      if ((await answer()) !== one) stop('the same answer for the same player picked twice', `"${one}" then "${await answer()}"`);
    }
    await broken('after picking teams and players');
    if (await page.evaluate(() => document.documentElement.scrollWidth) > 390) stop('no sideways scroll after picking', 'the page grew wider');

    // 5. Nothing to wait for: the page calls no other service, and throws no errors.
    if (away.length) stop('no calls to other hosts', [...new Set(away)].join(', '));
    if (errors.length) stop('no page errors', errors[0].slice(0, 120));
    console.log(`ok edges: 390 px wide, ${words} words from headline to pickers, clock dragged end to end twice with the same readings, ${tried} players on 3 teams all answered, no outside calls, no errors`);
  } finally { await browser.close(); }
})().catch((e) => { console.log(`FAIL edges: expected the page to run; saw ${String(e.message || e).split('\n')[0]}`); process.exit(1); });
