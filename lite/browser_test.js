// Plays the lite version in a real (headless) browser to check it works.
//
//   python build_web.py
//   npm install --no-save playwright-core      (or have Playwright installed)
//   node lite/browser_test.js build_web/site [screenshot folder]
//
// Uses Playwright's own Chromium when there is one, otherwise the Chrome
// installed on the machine (set CHROME_CHANNEL=chrome to insist on that).
'use strict';
const fs = require('fs');
const http = require('http');
const path = require('path');

let chromium;
for (const name of ['playwright', 'playwright-core', '/opt/node-tools/node_modules/playwright']) {
  try { chromium = require(name).chromium; break; } catch (error) { /* try the next */ }
}
if (!chromium) { console.error('Playwright is not installed: npm install --no-save playwright-core'); process.exit(2); }

const site = path.resolve(process.argv[2] || 'build_web/site');
const shots = process.argv[3];
const TYPES = { '.html': 'text/html', '.js': 'application/javascript', '.css': 'text/css',
                '.wasm': 'application/wasm', '.png': 'image/png' };

const server = http.createServer((request, response) => {
  let file = path.join(site, decodeURIComponent(request.url.split('?')[0]));
  if (file.endsWith(path.sep)) file = path.join(file, 'index.html');
  if (!file.startsWith(site) || !fs.existsSync(file)) { response.writeHead(404); return response.end(); }
  response.writeHead(200, { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream' });
  response.end(fs.readFileSync(file));
});

let failed = 0;
function check(name, ok, detail) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name + (detail ? '  ' + detail : ''));
  if (!ok) failed++;
}
const index = (name) => (8 - Number(name[1])) * 8 + (name.charCodeAt(0) - 97);

async function main() {
  await new Promise((resolve) => server.listen(0, resolve));
  const url = `http://localhost:${server.address().port}/lite/`;
  const options = process.env.CHROME_CHANNEL ? { channel: process.env.CHROME_CHANNEL } : {};
  const browser = await chromium.launch(options);
  const page = await browser.newPage({ viewport: { width: 1000, height: 760 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(String(error)));
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });

  const started = Date.now();
  await page.goto(url);
  await page.waitForFunction(() => window.chessLite, null, { timeout: 20000 });
  check('page and engine load', true, `(${Date.now() - started} ms)`);

  const click = (square) => page.click(`.square[data-index="${index(square)}"]`);
  const move = async (from, to) => { await click(from); await click(to); };
  const status = () => page.textContent('#status');
  const moves = () => page.evaluate(() => window.chessLite.state.moves.map((m) => m.san).join(' '));
  const shot = async (name) => { if (shots) await page.screenshot({ path: path.join(shots, name + '.png') }); };

  // --- Two players: legal-move marks, mate, undo and redo ---
  await page.click('#new-two');
  await click('e2');
  check('a selected pawn shows its two moves', await page.locator('.square.target').count() === 2);
  await click('e2');
  check('clicking it again clears them', await page.locator('.square.target').count() === 0);
  await move('e2', 'e5');
  check('an illegal move is not played', (await moves()) === '');
  await move('f2', 'f3'); await move('e7', 'e5'); await move('g2', 'g4'); await move('d8', 'h4');
  check('an unusual start has no opening name', (await page.textContent('#opening')) === '');
  check("fool's mate is recognised", /Checkmate\. Black wins/.test(await status()), await status());
  check('moves are written in standard notation', (await moves()) === 'f3 e5 g4 Qh4#', await moves());
  check('the checked king is marked', await page.locator('.square.check').count() === 1);
  await shot('lite_mate');
  const sounds = () => page.evaluate(() => window.chessLite.state.sounds.join(' '));
  check('moves, check and the end of the game make sounds', (await sounds()).endsWith('move move move check end'), await sounds());
  check('the page has an audio output', await page.evaluate(() => typeof (window.AudioContext || window.webkitAudioContext) === 'function'));
  await page.click('#undo');
  check('undo takes back one move', (await moves()) === 'f3 e5 g4' && /Black to move/.test(await status()));
  await page.keyboard.press('ArrowRight');
  check('redo plays it again', (await moves()) === 'f3 e5 g4 Qh4#');

  // --- Promotion (to a knight, with a capture) and castling ---
  await page.click('#new-two');
  for (const [from, to] of [['a2', 'a4'], ['b7', 'b5'], ['a4', 'b5'], ['a7', 'a6'], ['b5', 'a6'],
                            ['c8', 'b7'], ['a6', 'b7'], ['b8', 'c6'], ['b7', 'a8']]) await move(from, to);
  check('a pawn on the last rank asks what to become', await page.isVisible('#promotion'));
  await shot('lite_promotion');
  await page.click('#promotion button[data-piece="n"]');
  check('promotion to a knight', (await moves()).endsWith('bxa8=N'), await moves());
  for (const [from, to] of [['g8', 'f6'], ['g1', 'f3'], ['e7', 'e6'], ['e2', 'e3'], ['f8', 'e7'],
                            ['f1', 'e2'], ['e8', 'g8']]) await move(from, to);
  check('castling', (await moves()).endsWith('O-O'), await moves());
  check('capture, promotion and castling have their own sounds',
    /move move capture move capture move capture move promote/.test(await sounds()) && (await sounds()).endsWith('castle'), await sounds());
  await page.click('#sound');
  const quiet = await sounds();
  await move('d2', 'd3');
  check('sound can be switched off', (await sounds()) === quiet && (await page.textContent('#sound')) === 'Sound: off');
  await page.click('#sound');

  // --- Against the computer ---
  await page.fill('#level', '6');
  await page.click('#new-ai');
  await page.evaluate(() => { window.__frames = 0; const tick = () => { window.__frames++; requestAnimationFrame(tick); }; tick(); });
  const asked = Date.now();
  await move('e2', 'e4');
  await page.waitForFunction(() => window.chessLite.state.moves.length === 2, null, { timeout: 20000 });
  const frames = await page.evaluate(() => window.__frames);
  check('the computer answers 1. e4', true, `(${await moves()}, after ${Date.now() - asked} ms, ${frames} frames drawn meanwhile)`);
  check('the opening is named', /King's Pawn|Sicilian|French|Caro-Kann|Scandinavian|Pirc|Modern|Alekhine/.test(await page.textContent('#opening')),
    await page.textContent('#opening'));
  check('its search ran in the worker', (await page.evaluate(() => window.chessLite.worker())) === 'ready');
  await page.click('#undo');
  check('undo against the computer takes back both moves', (await moves()) === '');
  await page.click('#redo');
  check('redo brings both back', (await page.evaluate(() => window.chessLite.state.moves.length)) === 2);
  await shot('lite_game');

  await page.selectOption('#side', 'black');
  await page.waitForFunction(() => window.chessLite.state.moves.length === 1, null, { timeout: 20000 });
  check('playing Black: the computer moves first', true, `(${await moves()})`);
  check('playing Black: the board is turned round',
    (await page.getAttribute('#board .square:first-child', 'data-index')) === '63');

  // --- A phone-sized window ---
  await page.setViewportSize({ width: 390, height: 780 });
  const box = await page.locator('#board').boundingBox();
  check('the board fits a phone screen', box.width <= 390 && box.width >= 300 && Math.abs(box.width - box.height) < 2,
    `(${Math.round(box.width)} x ${Math.round(box.height)})`);
  check('no sideways scrolling on a phone', await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  await shot('lite_phone');

  check('no errors on the page', errors.length === 0, errors.join(' | '));
  await browser.close();
}

main().catch((error) => { console.error(error); failed++; })
  .finally(() => {
    server.close();
    console.log(failed ? 'LITE TEST FAILED' : 'LITE TEST PASSED');
    process.exit(failed ? 1 : 0);
  });
