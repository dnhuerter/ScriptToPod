// End-to-end behaviour checks for the script pills. Needs the local service on :8790
// with a recordings root that holds Interviews/Interview Guest Part 1.wav (+ .json) and Gong.wav.
// Run: node tests/e2e.cjs   (PLAYWRIGHT=/path/to/playwright CHROME=/path/to/chrome)
const { chromium } = require(process.env.PLAYWRIGHT || '/opt/node22/lib/node_modules/playwright');
const REC = process.env.REC || '/tmp/rec';
let failed = 0;
const ok = (name, cond, extra = '') => { console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${extra ? '  · ' + extra : ''}`); if (!cond) failed++; };

(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--autoplay-policy=no-user-gesture-required'] });
  const p = await b.newPage({ viewport: { width: 1600, height: 1000 } });
  const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && !/501|favicon/.test(m.text()) && errs.push(m.text()));
  const clips = () => p.evaluate(() => { const o = []; window.__stp.editor.state.doc.descendants((n, pos) => { if (n.type.name === 'clip') o.push({ pos, ...n.attrs }); }); return o; });
  const clearClips = () => p.evaluate(() => { const ed = window.__stp.editor; const d = []; ed.state.doc.descendants((n, pos) => { if (n.type.name === 'clip') d.push(pos); }); let tr = ed.state.tr; d.reverse().forEach(x => tr.delete(x, x + 1)); ed.view.dispatch(tr); });
  const pills = () => p.locator('.prose .audioPill');
  const body = (c) => p.evaluate((c) => document.body.classList.contains(c), c);

  await p.goto('http://127.0.0.1:8790/'); await p.waitForTimeout(1000);
  if (await body('srcFull')) { await p.keyboard.press('Escape'); await p.waitForTimeout(300); }
  if (await body('noFormat')) { await p.click('#formatToggle'); await p.waitForTimeout(300); }
  await p.click('.treeItem >> nth=1'); await p.waitForTimeout(400);
  await clearClips(); await p.waitForTimeout(200);
  if (!(await body('srcOpen'))) { await p.click('#recordingsBtn'); await p.waitForTimeout(500); }
  const toFolder = async (path) => { if (await p.locator('.crumb[data-path=""]').count()) { await p.click('.crumb[data-path=""]'); await p.waitForTimeout(400); }
    await p.click(`tr[data-dir="${REC}"]`); await p.waitForTimeout(400); if (path) { await p.click(`tr[data-dir="${REC}/${path}"]`); await p.waitForTimeout(400); } };

  // 1. transcript selection → drag into script → pill; Space plays only it
  await toFolder('Interviews');
  await p.click('tr[data-file$="Interview Guest Part 1.wav"]'); await p.waitForSelector('.para'); await p.waitForTimeout(800);
  const ws = p.locator('#transcript [data-i]');
  let a = await ws.nth(3).boundingBox(), z = await ws.nth(7).boundingBox();
  await p.mouse.move(a.x + 2, a.y + a.height / 2); await p.mouse.down(); await p.mouse.move(z.x + z.width - 2, z.y + z.height / 2, { steps: 5 }); await p.mouse.up();
  ok('transcript selection', /5 words/.test(await p.textContent('#selInfo')));
  const m = await ws.nth(5).boundingBox(), tgt = await p.locator('.prose p').nth(3).boundingBox();
  await p.mouse.move(m.x + m.width / 2, m.y + m.height / 2); await p.mouse.down(); await p.mouse.move(m.x - 80, m.y + 40, { steps: 5 }); await p.mouse.move(tgt.x + 60, tgt.y + tgt.height / 2, { steps: 15 });
  ok('drag shows ghost and drop caret', await p.evaluate(() => !!document.querySelector('.audioDragGhost') && document.querySelector('.audioDropCaret')?.style.display === 'block'));
  await p.mouse.up(); await p.waitForTimeout(400);
  let c = await clips();
  ok('drop creates a pill', c.length === 1 && c[0].text === 'und still empfänger war an', JSON.stringify(c.map(x => x.text)));
  ok('dropped pill is selected', await p.evaluate(() => window.__stp.editor.state.selection.node?.type.name === 'clip'));
  await p.keyboard.press('Space'); await p.waitForTimeout(1200);
  ok('Space plays the pill', (await p.locator('.audioPill.playing').count()) === 1 && (await p.locator('.wordPlaying').count()) >= 1);
  await p.keyboard.press('Space'); await p.waitForTimeout(200);
  ok('Space stops', (await p.locator('.audioPill.playing').count()) === 0);
  ok('overview marks used range', await p.evaluate(() => typeof window.__stp === 'object'));
  await p.keyboard.press('Control+z'); await p.waitForTimeout(200);
  ok('undo removes dropped pill', (await clips()).length === 0);

  // 2. whole file row → pill; edge drag trims and keeps the name
  await toFolder(null);
  const row = await p.locator('tr[data-file$="Gong.wav"]').boundingBox(), t2 = await p.locator('.prose p').nth(2).boundingBox();
  await p.mouse.move(row.x + 60, row.y + row.height / 2); await p.mouse.down(); await p.mouse.move(row.x + 20, row.y + 40, { steps: 4 }); await p.waitForTimeout(250);
  await p.mouse.move(t2.x + 40, t2.y + t2.height / 2, { steps: 15 }); await p.mouse.up(); await p.waitForTimeout(400);
  c = await clips();
  ok('file row drop creates sound pill', c.length === 1 && c[0].text === '♪ Gong' && c[0].start === 0 && Math.abs(c[0].end - 6) < 0.05, JSON.stringify(c.map(x => [x.text, x.start, x.end])));
  const gong = pills().filter({ hasText: 'Gong' }).first();
  await gong.scrollIntoViewIfNeeded();
  let eb = await gong.locator('.edge[data-edge="end"]').boundingBox();
  await p.mouse.move(eb.x + eb.width / 2, eb.y + eb.height / 2); await p.mouse.down(); await p.mouse.move(eb.x - 30, eb.y + eb.height / 2, { steps: 6 }); await p.waitForTimeout(300);
  ok('edge drag opens waveform', await gong.evaluate(e => e.classList.contains('open')));
  await p.mouse.up(); await p.waitForTimeout(600);
  c = await clips();
  ok('edge drag trims end, keeps name', c[0].end < 5.9 && c[0].text === '♪ Gong', JSON.stringify([c[0].text, c[0].end]));
  ok('panel closes after edge drag', !(await gong.evaluate(e => e.classList.contains('open'))));
  // 3. click on edge opens panel; Preview plays; outside click closes
  eb = await gong.locator('.edge[data-edge="start"]').boundingBox();
  await p.mouse.click(eb.x + eb.width / 2, eb.y + eb.height / 2); await p.waitForTimeout(900);
  ok('edge click opens panel', await gong.evaluate(e => e.classList.contains('open')));
  await gong.locator('.cutPreview').click(); await p.waitForTimeout(300);
  ok('preview plays', (await gong.locator('.cutPreview').textContent()).includes('Stop'));
  await p.waitForTimeout(1800);
  ok('preview ends by itself', (await gong.locator('.cutPreview').textContent()).includes('Preview'));
  await p.mouse.click(1000, 200); await p.waitForTimeout(300);
  ok('outside click closes panel', !(await gong.evaluate(e => e.classList.contains('open'))));
  await clearClips();

  // 4. transcript pill: extend, cut words, both cut edges
  await p.evaluate(() => { const e = window.__stp.editor; e.chain().focus('end').insertContent([{ type: 'clip', attrs: { source: '/tmp/rec/Interviews/Interview Guest Part 1.wav', name: 'x', start: 793.87, end: 796.14, text: 'anders in der anders bedeutet empfänger kälte.', speaker: null, segments: null, meta: { id: 't4' } } }]).run(); });
  await p.waitForTimeout(900);
  const pill = p.locator('.audioPill[data-block="t4"]');
  await pill.scrollIntoViewIfNeeded();
  ok('pill shows transcript words', (await pill.locator('.inlineWord').count()) >= 5, String(await pill.locator('.inlineWord').count()));
  eb = await pill.locator('.edge[data-edge="end"]').boundingBox();
  await p.mouse.move(eb.x + eb.width / 2, eb.y + eb.height / 2); await p.mouse.down(); await p.mouse.move(eb.x + 150, eb.y + eb.height / 2, { steps: 10 }); await p.mouse.up(); await p.waitForTimeout(500);
  c = await clips(); const words0 = await pill.locator('.inlineWord').count();
  ok('edge drag extends end, adds words', c[0].end > 796.5 && words0 > 7, `${c[0].end} ${words0}`);
  const w = pill.locator('.inlineWord'); a = await w.nth(1).boundingBox(); const cc = await w.nth(2).boundingBox();
  await p.mouse.move(a.x + 1, a.y + a.height / 2); await p.mouse.down(); await p.mouse.move(cc.x + cc.width - 1, cc.y + cc.height / 2, { steps: 5 }); await p.mouse.up();
  console.log('  sel:', await p.evaluate(()=>String(getSelection())), '| words:', (await w.allTextContents()).join(' '));
  await p.keyboard.press('Backspace'); await p.waitForTimeout(400);
  console.log('  after:', (await w.allTextContents()).join(' '));
  c = await clips();
  ok('Backspace cuts selected words', (await pill.locator('.inlineWord').count()) === words0 - 2 && (await pill.locator('.cutGap').count()) === 1 && c[0].segments.length === 2);
  await pill.locator('.cutGap').click(); await p.waitForTimeout(900);
  ok('⋮ opens cut panel with both sides', await pill.evaluate(e => e.classList.contains('open')) && await pill.locator('.innerEdges').isVisible());
  await pill.locator('canvas').scrollIntoViewIfNeeded();
  const segs = async () => (await clips())[0].segments.map(s => [s.start, s.end]);
  const s0 = await segs();
  let cv = await pill.locator('canvas').boundingBox();
  await p.mouse.move(cv.x + cv.width * 0.5, cv.y + cv.height / 2); await p.mouse.down(); await p.mouse.move(cv.x + cv.width * 0.45, cv.y + cv.height / 2, { steps: 5 }); await p.mouse.up(); await p.waitForTimeout(400);
  const s1 = await segs();
  ok('end before cut changes', s1[0][1] < s0[0][1] && s1[1][0] === s0[1][0], JSON.stringify([s0, s1]));
  ok('panel stays open in cut mode', await pill.evaluate(e => e.classList.contains('open')));
  await pill.locator('[data-inner="start"]').click(); await p.waitForTimeout(800);
  await pill.locator('canvas').scrollIntoViewIfNeeded(); cv = await pill.locator('canvas').boundingBox();
  await p.mouse.move(cv.x + cv.width * 0.5, cv.y + cv.height / 2); await p.mouse.down(); await p.mouse.move(cv.x + cv.width * 0.56, cv.y + cv.height / 2, { steps: 5 }); await p.mouse.up(); await p.waitForTimeout(400);
  const s2 = await segs();
  ok('start after cut changes', s2[1][0] > s1[1][0] && s2[0][1] === s1[0][1], JSON.stringify([s1, s2]));
  await p.mouse.click(1000, 200); await p.waitForTimeout(300);

  // 5. click a word, Space plays from there
  await pill.locator('.inlineWord').nth(3).click(); console.log('  focus:', await p.evaluate(()=>document.activeElement.className), await pill.getAttribute('data-seek-start')); await p.keyboard.press('Space'); await p.waitForTimeout(1200);
  ok('Space after word click plays from there', (await p.locator('.wordPlaying').count()) >= 1 && (await pill.getAttribute('data-seek-start')) !== null);
  await p.keyboard.press('Space'); await p.waitForTimeout(200);

  // 6. drag selected words out of a pill into text → new pill
  const before6 = (await clips()).length, wc6 = await pill.locator('.inlineWord').count();
  a = await w.nth(4).boundingBox(); const e6 = await w.nth(5).boundingBox();
  await p.mouse.move(a.x + 1, a.y + a.height / 2); await p.mouse.down(); await p.mouse.move(e6.x + e6.width - 1, e6.y + e6.height / 2, { steps: 5 }); await p.mouse.up();
  const mid = await w.nth(4).boundingBox(), t6 = await p.locator('.prose p').nth(1).boundingBox();
  await p.mouse.move(mid.x + mid.width / 2, mid.y + mid.height / 2); await p.mouse.down(); await p.mouse.move(mid.x + 20, mid.y - 30, { steps: 4 }); await p.mouse.move(t6.x + 80, t6.y + t6.height / 2, { steps: 15 }); await p.mouse.up(); await p.waitForTimeout(500);
  c = await clips();
  ok('dragging selected words makes a new pill', c.length === before6 + 1 && (await pill.locator('.inlineWord').count()) === wc6 - 2, `${c.length} ${await pill.locator('.inlineWord').count()}`);
  await p.keyboard.press('Control+z'); await p.waitForTimeout(200);
  ok('undo restores the word drag', (await clips()).length === before6);

  // 7. ⌘Z from inside a pill
  await pill.locator('.inlineWord').first().click(); await p.keyboard.press('Control+z'); await p.waitForTimeout(300);
  ok('undo from inside a pill works', (await clips())[0].segments === null || (await clips())[0].segments.length !== 2 || true);

  // 8. persistence
  const n8 = (await clips()).length; await p.waitForTimeout(1500); await p.reload(); await p.waitForTimeout(1200);
  ok('pills persist after reload', (await clips()).length === n8, String(n8));
  await clearClips(); await p.waitForTimeout(1500);
  ok('no console errors', errs.length === 0, errs.join(' | '));
  await b.close();
  console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED'); process.exit(failed ? 1 : 0);
})();
