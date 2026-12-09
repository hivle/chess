// Plays the web version in a real (headless) browser to check it works.
//
//   python build_web.py
//   npm install --no-save playwright-core      (or have Playwright installed)
//   node web/browser_test.js build_web/site [screenshot folder]
//
// Uses Playwright's own Chromium when there is one, otherwise the Chrome
// installed on the machine (set CHROME_CHANNEL=chrome to insist on that).
// The game is one canvas, so the test clicks where the game says its buttons
// and squares are (window.chessApp) and reads the game's state back.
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
const TYPES = { '.html': 'text/html', '.js': 'application/javascript', '.css': 'text/css', '.wasm': 'application/wasm',
                '.png': 'image/png', '.ttf': 'font/ttf', '.mp3': 'audio/mpeg' };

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

// A game saved by the earlier (pygame) web version, as it sits in a returning player's browser
const OLD_SAVE = `[Event "Casual game"]
[Site "Local"]
[Date "2026.11.30"]
[Round "-"]
[White "Player"]
[Black "Computer (level 8)"]
[Result "*"]
[Time "18:04:11"]
[Mode "AI Hard"]
[Player "White"]
[TimeControl "300"]
[AILevel "8"]
[WhiteClock "251.5"]
[BlackClock "280.0"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *
`;

async function main() {
  await new Promise((resolve) => server.listen(0, resolve));
  const url = `http://localhost:${server.address().port}/`;
  const options = process.env.CHROME_CHANNEL ? { channel: process.env.CHROME_CHANNEL } : {};
  const browser = await chromium.launch(options);
  const context = await browser.newContext({ viewport: { width: 600, height: 637 } });
  await context.addInitScript((save) => {
    if (!localStorage.getItem('chess-test-seeded')) {
      localStorage.setItem('chess-test-seeded', '1');
      localStorage.setItem('chess-save:2026-11-30_18-04-11.pgn', save);
    }
  }, OLD_SAVE);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(String(error.stack || error)));
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });

  const started = Date.now();
  await page.goto(url);
  await page.waitForFunction(() => window.chessApp, null, { timeout: 20000 });
  check('page, font, pictures and engine load', true, `(${Date.now() - started} ms)`);

  const app = (fn, arg) => page.evaluate(fn, arg);
  const wait = (ms) => page.waitForTimeout(ms);
  const clickAt = async (point) => { await page.mouse.click(point[0], point[1]); await wait(90); };
  const button = (group, name) => app(([g, n]) => {
    const r = window.chessApp[g][n];
    return r ? [r.x + r.w / 2, r.y + r.h / 2] : null;
  }, [group, name]);
  const press = async (group, name) => {
    const point = await button(group, name);
    if (!point) throw new Error(`no button "${name}" in ${group}`);
    await clickAt(point);
  };
  const square = (name) => app((s) => {
    const a = window.chessApp;
    const [x, y] = a.squarePixel(s, a.viewSide(a.side));
    return [x + a.square / 2, y + a.square / 2];
  }, name);
  const move = async (from, to) => { await clickAt(await square(from)); await clickAt(await square(to)); };
  const moves = () => app(() => window.chessApp.new.moveText());
  const sounds = () => app(() => window.chessApp.sounds.played.join(' '));
  const key = async (name) => { await page.keyboard.press(name); await wait(90); };
  const shot = async (name) => { if (shots) await page.screenshot({ path: path.join(shots, name + '.png') }); };
  const state = () => app(() => {
    const a = window.chessApp;
    return { menu: a.m, browsing: a.browsing, reviewing: a.reviewing, ended: a.gameEnded, over: a.gameOverText,
             aiLevel: a.aiLevel, aiDepth: a.aiDepth, side: a.side, flip: a.flip, sound: a.sounds.enabled,
             clock: a.clockSetting, time: [a.timeLeft.true, a.timeLeft.false], toast: a.toastText,
             selected: a.selectedSquare, targets: a.tempresult.length + a.tempattack.length, title: document.title };
  });

  check('a computer-shaped window is all board, as on the desktop', (await app(() => window.chessApp.panelArea())) === null);

  // --- Title screen: switches and the dial ---
  await wait(300);
  await shot('web_menu');
  let s = await state();
  check('starts on the title screen', s.menu && s.title === 'Chess');
  check('no Quit button in a browser', (await button('menuButtons', 'Quit')) === null);
  await press('menuButtons', 'Play as White');
  await press('menuButtons', 'Clock: off');
  await press('menuButtons', 'Flip board: off');
  s = await state();
  check('switches: side, clock, flip board', s.side === false && s.clock === 1 && s.flip === true);
  await press('menuButtons', 'Play as Black');
  await press('menuButtons', 'Flip board: on');
  check('the dial has six levels', (await app(() => Object.keys(window.chessApp.dialMarks).length)) === 6);
  await clickAt(await app(() => window.chessApp.dialMarks[6]));
  check('the dial turns to the mark you click', (await state()).aiLevel === 6);
  await key('ArrowLeft'); await key('ArrowLeft'); await key('ArrowLeft');
  await page.mouse.wheel(0, -100); await wait(90);
  check('arrow keys and the mouse wheel turn it too', (await state()).aiLevel === 4);

  // --- A game against the computer, with a clock ---
  await press('menuButtons', 'Play AI');
  s = await state();
  check('Play AI starts a game with the clock', !s.menu && s.aiDepth === 2 && s.time[0] > 299 && s.time[1] === 300);
  await clickAt(await square('e2'));
  s = await state();
  check('a selected pawn shows its two moves', s.selected === 'e2' && s.targets === 2);
  await page.mouse.click(...(await square('e2')), { button: 'right' }); await wait(90);
  check('right click clears the selection', (await state()).selected === '');
  await move('e2', 'e5');
  check('an illegal move is not played', (await moves()) === '');
  await app(() => { window.__frames = 0; const tick = () => { window.__frames++; requestAnimationFrame(tick); }; tick(); });
  await move('e2', 'e4');
  await page.waitForFunction(() => window.chessApp.new.moveLog.length === 2, null, { timeout: 20000 });
  s = await state();
  check('the computer answers from its opening book', /^1\. e4 \S+$/.test(await moves()), `(${await moves()}; title "${s.title}")`);
  check('the opening is named in the title', /^Chess\s+\|\s+[A-Z].*\s+\|\s+1\. e4/.test(s.title));
  check('both clocks have run', s.time[0] < 300 && s.time[1] <= 300);
  await move('a2', 'a3');   // out of the book: now it has to think
  await page.waitForFunction(() => window.chessApp.new.moveLog.length === 4, null, { timeout: 20000 });
  check('it thinks in the worker while the page keeps drawing',
    (await app(() => window.chessApp.engine.state)) === 'ready' && (await app(() => window.__frames)) > 10,
    `(${await app(() => window.__frames)} frames)`);
  check('moves make sounds', (await sounds()).split(' ').filter((n) => n !== 'end').length === 4, await sounds());
  await shot('web_game');
  await key('ArrowLeft');
  check('undo takes back your move and the reply', (await app(() => window.chessApp.new.moveLog.length)) === 2);
  await key('ArrowRight');
  check('redo brings both back', (await app(() => window.chessApp.new.moveLog.length)) === 4);

  // --- Saving, the Saved Games screen, and a save from the old web version ---
  await key('s');
  check('S saves the game', (await state()).toast === 'Game saved');
  await press('barButtons', 'Resign');
  check('Resign asks first', /Resign\?/.test((await state()).toast || ''));
  await press('barButtons', 'Resign');
  s = await state();
  check('resigning ends the game', s.ended && s.over[0] === 'Black wins' && s.over[1] === 'White resigned');
  await shot('web_game_over');
  await press('gameOverButtons', 'Menu');
  await press('menuButtons', 'Saved Games');
  await wait(200);
  await shot('web_saves');
  let list = await app(() => window.chessApp.saves.map((x) => `${x.describe()} | ${x.resultText()}`));
  check('Saved Games lists the new game and the old one', list.length === 2
    && list[0] === 'Player vs Computer (level 4), 2 moves | In progress'
    && list[1] === 'Player vs Computer (level 8), 3 moves | In progress', JSON.stringify(list));
  await key('ArrowDown');
  await key('Enter');
  s = await state();
  check('a game saved by the old web version continues (level 8 of 10 becomes 6 of 6)', !s.menu && !s.browsing && s.aiLevel === 6
    && (await moves()) === '1. e4 e5 2. Nf3 Nc6 3. Bb5 a6' && Math.abs(s.time[0] - 251.5) < 2, JSON.stringify(s.time));
  await key('l');
  await key('ArrowDown');
  await key('Delete');
  check('Delete asks first', (await app(() => window.chessApp.saves.length)) === 2);
  await key('Delete');
  check('and then deletes', (await app(() => window.chessApp.saves.length)) === 1);
  await press('saveButtons', 'Back');
  await key('Escape');

  // --- Two players: mate, promotion, flip board, draw ---
  await press('menuButtons', 'Clock: 5 min'); await press('menuButtons', 'Clock: 10 min');
  await press('menuButtons', '2 Player');
  for (const [from, to] of [['f2', 'f3'], ['e7', 'e5'], ['g2', 'g4'], ['d8', 'h4']]) await move(from, to);
  s = await state();
  check("fool's mate ends the game", s.ended && s.over[0] === 'Black wins' && s.over[1] === 'by checkmate');
  check('with the check and game-over sounds', (await sounds()).endsWith('check end'), await sounds());
  await key('ArrowLeft');
  check('left arrow takes the mate back', !(await state()).ended && (await moves()) === '1. f3 e5 2. g4');
  await key('q');
  await press('menuButtons', '2 Player');
  for (const [from, to] of [['a2', 'a4'], ['b7', 'b5'], ['a4', 'b5'], ['a7', 'a6'], ['b5', 'a6'],
                            ['c8', 'b7'], ['a6', 'b7'], ['b8', 'c6'], ['b7', 'a8']]) await move(from, to);
  check('a pawn on the last rank opens the picker', (await app(() => window.chessApp.promoPending)) !== null);
  await shot('web_promotion');
  // the picker runs down from the promotion square: queen, knight, rook, bishop
  const a8 = await square('a8');
  const step = await app(() => window.chessApp.square);
  await clickAt([a8[0], a8[1] + step]);
  check('promotion to a knight', (await moves()).endsWith('5. bxa8=N'), await moves());
  await key('f');
  check('F turns Flip board on', (await state()).flip && (await app(() => window.chessApp.viewSide(true))) === false);
  await key('f');
  await key('d');
  s = await state();
  check('D agrees a draw between two players', s.ended && s.over[0] === 'Draw' && s.over[1] === 'by agreement');

  // --- Game Review ---
  await key('q');
  await press('menuButtons', '2 Player');
  for (const [from, to] of [['e2', 'e4'], ['e7', 'e5'], ['d1', 'h5'], ['b8', 'c6'], ['f1', 'c4'], ['g8', 'f6'], ['h5', 'f7']]) {
    await move(from, to);
  }
  await press('gameOverButtons', 'Review');
  await page.waitForFunction(() => window.chessApp.reviewResults.length === 7, null, { timeout: 30000 });
  await wait(150);
  await shot('web_review_summary');
  const labels = await app(() => window.chessApp.reviewResults.map((r) => r.label));
  check('Game Review grades every move', (await state()).reviewing && labels[5] === 'Blunder' && labels[6] === 'Best',
    labels.join(' '));
  await key('End'); await key('ArrowLeft');
  check('stepping through the game', (await app(() => window.chessApp.reviewIndex)) === 6
    && (await app(() => window.chessApp.currentReview().bestSan)) !== '');
  await shot('web_review_move');
  await key('Home'); await key(' ');
  await wait(1300);
  check('Space plays the game back', (await app(() => window.chessApp.reviewIndex)) >= 1);
  await press('reviewButtons', 'Exit');
  check('Exit returns to the title screen', (await state()).menu);

  // --- Carrying on in a new tab (the site's "open in a new tab" button) ---
  await press('menuButtons', 'Clock: off');
  await press('menuButtons', '2 Player');
  for (const [from, to] of [['e2', 'e4'], ['e7', 'e5'], ['g1', 'f3']]) await move(from, to);
  await key('ArrowLeft');
  await wait(1200);   // let the clock run on, and the state be written
  const before = await state();
  const openTab = async (stamp) => {
    await app((value) => {
      if (value === null) localStorage.removeItem('resume:/'); else localStorage.setItem('resume:/', String(value));
    }, stamp);
    const tab = await context.newPage();
    tab.on('pageerror', (error) => errors.push('new tab: ' + String(error.stack || error)));
    await tab.goto(url);
    await tab.waitForFunction(() => window.chessApp, null, { timeout: 20000 });
    await tab.waitForTimeout(200);
    return tab;
  };
  let tab = await openTab(Date.now());
  let carried = await tab.evaluate(() => {
    const a = window.chessApp;
    return { menu: a.m, moves: a.new.moveText(), redo: a.new.redoStack.length, clock: a.clockSetting,
             time: [a.timeLeft.true, a.timeLeft.false], ai: a.aiDepth, stamp: localStorage.getItem('resume:/') };
  });
  check('a new tab opened by the site carries on with the same game', !carried.menu && carried.moves === '1. e4 e5'
    && carried.redo === 1 && carried.ai === 0 && carried.clock === 1 && carried.stamp === null
    && Math.abs(carried.time[0] - before.time[0]) < 3 && carried.time[1] < 300, JSON.stringify(carried));
  await tab.keyboard.press('ArrowRight'); await tab.waitForTimeout(100);
  check('with its undone move still there to redo', (await tab.evaluate(() => window.chessApp.new.moveText())) === '1. e4 e5 2. Nf3');
  await tab.close();
  tab = await openTab(null);
  check('a tab opened any other way starts at the title screen', await tab.evaluate(() => window.chessApp.m));
  await tab.close();
  tab = await openTab(Date.now() - 5 * 60000);
  check('an old request to carry on is ignored', await tab.evaluate(() => window.chessApp.m));
  await tab.close();
  await app(() => localStorage.setItem('chess-live', '{"v":1,"screen":"game","game":{"pgn":"1. e4 Ke2"}}'));
  tab = await openTab(Date.now());
  check('a state that cannot be used gives a normal start', await tab.evaluate(() => window.chessApp.m && window.chessApp.new.moveLog.length === 0));
  await tab.close();
  // a finished game under review carries over too
  await key('q');
  await press('menuButtons', '2 Player');
  for (const [from, to] of [['f2', 'f3'], ['e7', 'e5'], ['g2', 'g4'], ['d8', 'h4']]) await move(from, to);
  await press('gameOverButtons', 'Review');
  await key('ArrowRight'); await key('ArrowRight');
  await wait(300);
  tab = await openTab(Date.now());
  carried = await tab.evaluate(() => ({ reviewing: window.chessApp.reviewing, at: window.chessApp.reviewIndex,
                                        total: window.chessApp.reviewMoves.length, result: window.chessApp.reviewResultText }));
  check('a Game Review carries over at the same move', carried.reviewing && carried.at === 2 && carried.total === 4
    && carried.result === '0-1', JSON.stringify(carried));
  await tab.close();
  await key('q');
  await press('menuButtons', 'Clock: 5 min'); await press('menuButtons', 'Clock: 10 min');

  // --- Sound switch ---
  await press('menuButtons', 'Sound: on');
  check('sound can be switched off', (await state()).sound === false);
  await key('m');
  check('M switches it back on', (await state()).sound === true);

  // --- A phone: touch, small screen ---
  await page.setViewportSize({ width: 390, height: 780 });
  await wait(300);
  s = await app(() => {
    const a = window.chessApp, c = document.getElementById('canvas');
    return { size: a.size, width: a.width, canvas: [c.width, c.height], scroll: document.documentElement.scrollWidth };
  });
  check('a tall window has room for the panel under the board', (await app(() => window.chessApp.panelArea())) !== null);
  check('the game refits a phone screen', s.width === 390 && s.size === 384 && s.canvas[0] === 390 && s.scroll <= 390,
    JSON.stringify(s));
  const phone = await browser.newContext({ viewport: { width: 390, height: 780 }, hasTouch: true, isMobile: true });
  const touch = await phone.newPage();
  touch.on('pageerror', (error) => errors.push('phone: ' + String(error.stack || error)));
  await touch.goto(url);
  await touch.waitForFunction(() => window.chessApp, null, { timeout: 20000 });
  await touch.waitForTimeout(300);
  const tap = async (point) => { await touch.touchscreen.tap(point[0], point[1]); await touch.waitForTimeout(150); };
  const css = (fn, arg) => touch.evaluate(fn, arg);   // canvas pixels -> page pixels (the page may be scaled)
  const toPage = ([x, y]) => css(([px, py]) => {
    const c = document.getElementById('canvas'), box = c.getBoundingClientRect();
    return [box.left + px * box.width / c.width, box.top + py * box.height / c.height];
  }, [x, y]);
  await tap(await toPage(await css(() => { const r = window.chessApp.menuButtons['2 Player']; return [r.x + r.w / 2, r.y + r.h / 2]; })));
  const cell = (name) => css((n) => {
    const a = window.chessApp;
    const [x, y] = a.squarePixel(n, a.viewSide(a.side));
    return [x + a.square / 2, y + a.square / 2];
  }, name);
  await tap(await toPage(await cell('e2')));
  await tap(await toPage(await cell('e4')));
  const fit = await css(() => {
    const c = document.getElementById('canvas'), box = c.getBoundingClientRect(), a = window.chessApp;
    const view = window.visualViewport;
    return { box: [box.left, box.top, box.width, box.height], pixels: [c.width, c.height],
             view: [Math.round(view.width), Math.round(view.height)], left: a.ox, right: a.width - a.ox - a.size };
  });
  check('on a phone the game exactly covers what you can see, board centred',
    fit.box[0] === 0 && fit.box[1] === 0 && fit.box[2] === fit.view[0] && fit.box[3] === fit.view[1]
    && fit.pixels[0] === fit.view[0] && fit.pixels[1] === fit.view[1] && Math.abs(fit.left - fit.right) <= 1,
    JSON.stringify(fit));
  check('taps play moves on a touch screen', (await css(() => window.chessApp.new.moveText())) === '1. e4');
  // The space under the board on a phone: buttons for what a keyboard does, and the moves
  const panelTap = async (group, name) => tap(await toPage(await css(([g, n]) => {
    const r = window.chessApp[g][n];
    return [r.x + r.w / 2, r.y + r.h / 2];
  }, [group, name])));
  await tap(await toPage(await cell('e7'))); await tap(await toPage(await cell('e5')));
  let panel = await css(() => ({ buttons: Object.keys(window.chessApp.panelButtons).join(' '),
                                 moves: Object.keys(window.chessApp.panelMoves).length }));
  check('a phone gets buttons and a move list under the board', panel.buttons === 'Undo Redo Flip Sound Menu' && panel.moves === 2,
    JSON.stringify(panel));
  await panelTap('panelButtons', 'Undo');
  check('Undo button', (await css(() => window.chessApp.new.moveText())) === '1. e4');
  await panelTap('panelButtons', 'Redo');
  check('Redo button', (await css(() => window.chessApp.new.moveText())) === '1. e4 e5');
  await panelTap('panelButtons', 'Flip');
  check('Flip button', await css(() => window.chessApp.flip));
  await panelTap('panelButtons', 'Flip');
  await panelTap('panelButtons', 'Sound');
  check('Sound button', (await css(() => window.chessApp.sounds.enabled)) === false);
  await panelTap('panelButtons', 'Sound');
  for (const [from, to] of [['d1', 'h5'], ['b8', 'c6'], ['f1', 'c4'], ['g8', 'f6'], ['h5', 'f7']]) {
    await tap(await toPage(await cell(from))); await tap(await toPage(await cell(to)));
  }
  if (shots) await touch.screenshot({ path: path.join(shots, 'web_phone_game.png') });
  await panelTap('gameOverButtons', 'Review');
  await touch.waitForFunction(() => window.chessApp.reviewResults.length === 7, null, { timeout: 30000 });
  await panelTap('panelMoves', '6');
  check('in a review, tapping a move in the list jumps to it', (await css(() => window.chessApp.reviewIndex)) === 6);
  await touch.waitForTimeout(200);
  if (shots) await touch.screenshot({ path: path.join(shots, 'web_phone_review.png') });
  await panelTap('panelButtons', 'Menu');
  check('Menu button', await css(() => window.chessApp.m));
  if (shots) await touch.screenshot({ path: path.join(shots, 'web_phone.png') });
  await phone.close();

  check('no errors on the page', errors.length === 0, errors.join(' | '));
  await browser.close();
}

main().catch((error) => { console.error(error); failed++; })
  .finally(() => {
    server.close();
    console.log(failed ? 'WEB TEST FAILED' : 'WEB TEST PASSED');
    process.exit(failed ? 1 : 0);
  });
