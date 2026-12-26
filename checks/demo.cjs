// demo: the demo moment through the real page, by the clicks a stranger would make.
// Run: BASE_URL=http://localhost:3000 node checks/demo.cjs
// Exits 0 only when the goal is met. Prints one line.
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const BASE = process.env.BASE_URL;

function stop(expected, saw) { console.log(`FAIL demo: expected ${expected}; saw ${saw}`); process.exit(1); }

(async () => {
  if (!BASE) stop('BASE_URL to be set', 'nothing');
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    await page.goto(BASE, { waitUntil: 'networkidle', timeout: 30000 });
    const text = async (id) => { const el = page.locator(`[data-testid="${id}"]`).first(); return (await el.count()) ? (await el.innerText()).replace(/\s+/g, ' ').trim() : null; };
    const pct = (s) => (s && /(\d+)\s*%/.test(s) ? +RegExp.$1 : null);

    // 0. The page opens on an answer: minutes for Mgbako at a 20 in 100 risk, from the committed planning rates.
    const plan = JSON.parse(require('fs').readFileSync(require('path').join(__dirname, '../web/data/planning.json'), 'utf8'));
    const want0 = Math.floor((-Math.log(1 - plan.opens_on) / plan.by_group[1].per_40) * 40 * 2) * 30;
    const h0 = (await page.locator('h1').innerText()).replace(/\s+/g, ' '), say = `${Math.floor(want0 / 60)}:${String(want0 % 60).padStart(2, '0')}`;
    if (!/Mgbako/i.test(h0) || !h0.replace(/\s/g, '').includes(say)) stop(`a first headline that gives Mgbako ${say}`, `"${h0}"`);
    if (plan.test.marks.passed !== true) stop('planning rates that passed the marks in docs/PLANNING_TEST.md', JSON.stringify(plan.test.marks));

    // 1. The board opens just before halftime. One step right and the lamps snap on.
    const before = pct(await text('lit'));
    if (before === null) stop('a board readout [data-testid="lit"] with the share on the floor', 'none');
    const strip = page.locator('[data-testid="clock-strip"]');
    if (!(await strip.count())) stop('the clock strip [data-testid="clock-strip"]', 'none');
    await strip.focus();
    await page.keyboard.press('ArrowRight');
    const after = pct(await text('lit'));
    if (!(before < 40 && after > 80)) stop('under 40% lit before halftime and over 80% one step later', `${before}% then ${after}%`);
    const lampsLit = await page.locator('[data-testid="lamp"][data-on="true"]').count();
    if (lampsLit !== after) stop(`${after} lit lamps on the board to match the readout`, lampsLit);

    // 2. The board's headline is the snap, with both numbers. No points on the board.
    const h1 = (await page.locator('[data-testid="board"] h2').first().innerText()).replace(/\s+/g, ' ');
    if (!h1.includes(`${before}%`) || !h1.includes(`${after}%`)) stop(`a headline with ${before}% and ${after}%`, `"${h1}"`);
    const board = await text('board');
    if (board === null || /point/i.test(board)) stop('a board [data-testid="board"] with clock and share only, no points', board === null ? 'no board' : 'the word "point" on the board');
    if (/still have two fouls/i.test(board)) stop('no claim that second-half players still have two fouls', '"still have two fouls"');
    await page.keyboard.press('ArrowLeft');

    // 3. One sentence on points, to halftime, with one call word that matches its range.
    const call = page.locator('[data-testid="call"]').first();
    if (!(await call.count())) stop('one call word [data-testid="call"] with data-lo and data-hi', 'none');
    const word = (await call.innerText()).trim();
    const lo = parseFloat(await call.getAttribute('data-lo')), hi = parseFloat(await call.getAttribute('data-hi'));
    const priced = (await call.getAttribute('data-priced')) !== 'false';
    const want = !priced ? 'Cannot price it' : hi < 0 ? 'Sit' : lo > 0 ? 'Play' : 'Too close to call';
    if (word !== want) stop(`the call "${want}" for a range of ${lo} to ${hi}, priced ${priced}`, `"${word}"`);
    const line = await text('points-line');
    if (!line || !/halftime/i.test(line) || /final buzzer/i.test(line)) stop('a points sentence [data-testid="points-line"] that runs to halftime', line || 'none');
    const body = await page.locator('body').innerText();
    for (const bad of ['Not built yet', 'looks right', 'never saw']) if (body.includes(bad)) stop(`no "${bad}" on the page`, 'it is there');
    if (/holdout|held out|unseen/i.test(body) === false && !/2026/.test(line + body)) stop('the 2026 test named on the page', 'nothing');

    // 4. The real case is loaded: Indiana, Mgbako, his chance of a third foul, his coach's words.
    const team = page.locator('select[data-testid="team"]'), player = page.locator('select[data-testid="player"]');
    if (!(await team.count()) || !(await player.count())) stop('a team picker and a player picker (select[data-testid="team"], select[data-testid="player"])', 'none');
    const picked = async (sel) => sel.evaluate((s) => s.options[s.selectedIndex] ? s.options[s.selectedIndex].text : '');
    if (!/Indiana/.test(await picked(team)) || !/Mgbako/.test(await picked(player))) stop('the page to open on Indiana and Mgbako', `${await picked(team)} / ${await picked(player)}`);
    const chance = async () => { const s = await text('third-chance'); return s && /(\d+) in 100/.test(s) ? +RegExp.$1 : null; };
    const group = async () => ((await text('foul-group')) || '').toLowerCase().match(/low|middle|high/)?.[0] || null;
    const c0 = await chance(), g0 = await group();
    if (c0 === null || g0 === null) stop('his chance as "N in 100" [data-testid="third-chance"] and his group low, middle or high [data-testid="foul-group"]', `${await text('third-chance')} / ${await text('foul-group')}`);
    // More minutes with two fouls, higher chance. Every choice, in order.
    const mins = page.locator('select[data-testid="minutes"]');
    if (!(await mins.count())) stop('a picker for the minutes he plays (select[data-testid="minutes"])', 'none');
    const start = await mins.inputValue(), climb = [];
    for (const v of await mins.evaluate((s) => [...s.options].map((o) => o.value))) { await mins.selectOption(v); climb.push(await chance()); }
    if (climb.length < 3 || climb.some((c, i) => c === null || (i && c <= climb[i - 1]))) stop('a chance that goes up with every step in minutes', climb.join(', '));
    await mins.selectOption(start);
    if (!body.includes('I probably should have played')) stop("the coach's quote under the case", 'no quote');

    // 5. A stranger picks another team and player, and the number is about that player.
    const purdue = await team.evaluate((s) => [...s.options].find((o) => /^Purdue\b(?! Fort)/.test(o.text))?.value ?? null);
    if (purdue === null) stop('Purdue in the team picker', 'not listed');
    await team.selectOption(purdue);
    const names = await player.evaluate((s) => [...s.options].filter((o) => o.value).map((o) => [o.value, o.text]));
    if (names.length < 3 || names.some(([, n]) => /Mgbako/.test(n))) stop("Purdue's own players in the player picker", names.map((x) => x[1]).join(', ') || 'none');
    const seen = new Map();
    for (const [v, n] of names) {
      await player.selectOption(v);
      const c = await chance(), g = await group();
      if (c === null || g === null) stop(`a chance and a group for ${n}`, `${await text('third-chance')} / ${await text('foul-group')}`);
      if (seen.has(g) && seen.get(g) !== c) stop(`one chance per group for the same minutes`, `${g}: ${seen.get(g)} and ${c}`);
      seen.set(g, c);
    }
    if (seen.size < 2) stop('Purdue players in at least two foul-rate groups, with different chances', [...seen].join(' '));
    console.log(`ok demo: ${before}% lit, one step later ${after}%; call "${word}" (${lo} to ${hi}); Mgbako ${g0} ${c0} in 100 at ${start} minutes (${climb.join(', ')}); Purdue ${[...seen].map(([g, c]) => `${g} ${c} in 100`).join(', ')}`);
  } finally { await browser.close(); }
})().catch((e) => { console.log(`FAIL demo: expected the page to run; saw ${String(e.message || e).split('\n')[0]}`); process.exit(1); });
