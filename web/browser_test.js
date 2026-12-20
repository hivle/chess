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
  // Click the clock switch until it says `label` (it steps through six clocks)
  const clockTo = async (label) => {
    for (let i = 0; i < 8; i++) {
      const names = await app(() => Object.keys(window.chessApp.menuButtons));
      const now = names.find((n) => n.startsWith('Clock:'));
      if (now === label) return;
      await press('menuButtons', now);
    }
    throw new Error('the clock switch never said ' + label);
  };
  // Dragging: press on a square and keep holding, carry the piece somewhere, let go
  const hold = async (from) => { await page.mouse.move(...(await square(from))); await page.mouse.down(); await wait(60); };
  const carry = async (point) => { await page.mouse.move(point[0], point[1], { steps: 4 }); await wait(60); };
  const letGo = async () => { await page.mouse.up(); await wait(90); };
  const drag = async (from, to) => { await hold(from); await carry(await square(to)); await letGo(); };
  const pixel = (point) => app(([x, y]) => {
    const c = document.getElementById('canvas');
    return Array.from(c.getContext('2d').getImageData(Math.floor(x), Math.floor(y), 1, 1).data).join(',');
  }, point);
  const moves = () => app(() => window.chessApp.new.moveText());
  const sounds = () => app(() => window.chessApp.sounds.played.join(' '));
  const key = async (name) => { await page.keyboard.press(name); await wait(90); };
  const shot = async (name) => { if (shots) await page.screenshot({ path: path.join(shots, name + '.png') }); };
  const state = () => app(() => {
    const a = window.chessApp;
    return { menu: a.m, browsing: a.browsing, reviewing: a.reviewing, ended: a.gameEnded, over: a.gameOverText,
             aiLevel: a.aiLevel, aiDepth: a.aiDepth, side: a.side, flip: a.flip, sound: a.sounds.enabled,
             clock: a.clockSetting, time: [a.timeLeft.true, a.timeLeft.false], toast: a.toastText,
             selected: a.selectedSquare, targets: a.tempresult.length + a.tempattack.length, title: document.title,
             dragging: a.dragging, dragFrom: a.dragFrom, promo: a.promoPending };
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

  // --- The menu keeps still; clocks with an increment ---
  const switchTops = () => app(() => {
    const a = window.chessApp;
    return Object.entries(a.menuButtons).filter(([k]) => /^(Clock|Flip board|Sound|Play as)/.test(k) || k === 'AI level')
      .map(([, r]) => r.y).sort((x, y) => x - y).join(',');
  });
  const still = await switchTops();
  const clockLabels = [];
  let moved = false;
  for (let i = 0; i < 6; i++) {
    clockLabels.push(await app(() => Object.keys(window.chessApp.menuButtons).find((n) => n.startsWith('Clock:'))));
    await press('menuButtons', clockLabels[i]);
    if ((await switchTops()) !== still) moved = true;
  }
  check('six clocks, three with an increment', clockLabels.join(' | ')
    === 'Clock: 5 min | Clock: 10 min | Clock: 3 min +2 | Clock: 5 min +3 | Clock: 10 min +5 | Clock: off', clockLabels.join(' | '));
  await press('menuButtons', 'Flip board: off');
  if ((await switchTops()) !== still) moved = true;
  await press('menuButtons', 'Flip board: on');
  check('the menu does not move when a switch changes', !moved && (await switchTops()) === still);
  await clockTo('Clock: 5 min +3');
  await press('menuButtons', '2 Player');
  await wait(1100);
  await move('e2', 'e4');
  await wait(150);
  let timed = await state();
  check('a move adds the increment to your clock', timed.time[0] > 300.5 && timed.time[0] < 302.5 && timed.time[1] <= 300,
    JSON.stringify(timed.time));
  await key('s');
  await key('q');
  await clockTo('Clock: off');
  await press('menuButtons', 'Saved Games');
  await key('Enter');
  timed = await state();
  check('a saved game keeps its increment', timed.clock === 4 && (await app(() => window.chessApp.clockIncrement())) === 3,
    JSON.stringify(timed));
  await key('l'); await key('Delete'); await key('Delete'); await key('Escape');
  await key('q');
  await clockTo('Clock: 5 min');
  await app(() => { window.chessApp.sounds.played.length = 0; });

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
  await clockTo('Clock: off');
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

  // --- Drag to move: hold a piece, carry it, let go ---
  await key('q');
  await press('menuButtons', '2 Player');
  const e2 = await square('e2'), e4 = await square('e4');
  const pawnPixel = await pixel(e2);
  await hold('e2');
  s = await state();
  check('pressing on a piece selects it and shows its moves', s.selected === 'e2' && s.targets === 2 && !s.dragging);
  await carry(e4);
  s = await state();
  check('moving the mouse with the button held lifts the piece', s.dragging && s.dragFrom === 'e2' && s.targets === 2
    && (await moves()) === '');
  check('it is drawn under the mouse, and its own square shows empty',
    (await pixel(e4)) === pawnPixel && (await pixel(e2)) !== pawnPixel);
  await shot('web_drag');
  await letGo();
  s = await state();
  check('letting go on a legal square plays the move', (await moves()) === '1. e4' && !s.dragging && s.dragFrom === ''
    && s.selected === '' && (await sounds()).endsWith('move'), await sounds());
  await drag('e7', 'e4');
  s = await state();
  check('dragged to an illegal square, the piece goes back and stays selected', (await moves()) === '1. e4'
    && !s.dragging && s.dragFrom === '' && s.selected === 'e7' && s.targets === 2);
  await clickAt(await square('e5'));
  check('and a click can then finish the move', (await moves()) === '1. e4 e5');
  await hold('g1');
  await carry(await button('barButtons', 'Resign'));
  await letGo();
  s = await state();
  check('let go off the board, it goes back (and presses no button)', (await moves()) === '1. e4 e5' && s.selected === 'g1'
    && !s.dragging && !s.ended && (await app(() => window.chessApp.confirmResignUntil)) === 0);
  await hold('g1');
  const g1 = await square('g1');
  await carry([g1[0] + 2, g1[1] - 2]);
  check('a small wobble while pressing is a click, not a drag', !(await state()).dragging);
  await letGo();
  await clickAt(await square('f3'));
  check('click, then click, still plays a move', (await moves()) === '1. e4 e5 2. Nf3');
  // ways out of a drag: Escape, the right button, the browser taking the pointer away, another window
  await hold('b8'); await carry(await square('c6'));
  await key('Escape');
  s = await state();
  check('Escape puts a dragged piece back without leaving the game', !s.dragging && !s.menu && s.selected === 'b8');
  await letGo();
  await hold('b8'); await carry(await square('c6'));
  await page.mouse.down({ button: 'right' }); await page.mouse.up({ button: 'right' }); await wait(90);
  s = await state();
  check('so does a right click, which also deselects', !s.dragging && s.dragFrom === '' && s.selected === '');
  await letGo();
  await hold('b8'); await carry(await square('c6'));
  await app(() => window.dispatchEvent(new Event('blur')));
  await wait(90);
  check('and the page losing the focus', !(await state()).dragging);
  await letGo();
  await hold('b8'); await carry(await square('c6'));
  await app(([x, y]) => window.dispatchEvent(new PointerEvent('pointercancel',
    { isPrimary: true, pointerId: 1, clientX: x, clientY: y, bubbles: true })), await square('c6'));
  await wait(90);
  s = await state();
  check('and the browser cancelling the pointer', !s.dragging && s.dragFrom === '');
  await letGo();
  check('none of which played a move', (await moves()) === '1. e4 e5 2. Nf3', await moves());
  await key('ArrowLeft');
  await hold('g1'); await carry(await square('f3'));
  await key('ArrowLeft');
  s = await state();
  check('undo in the middle of a drag leaves nothing stuck', !s.dragging && s.dragFrom === '' && (await moves()) === '1. e4');
  await letGo();
  check('and letting go afterwards plays nothing', (await moves()) === '1. e4');
  // captures and promotion by dragging, for both colours
  await key('q');
  await press('menuButtons', '2 Player');
  for (const [from, to] of [['a2', 'a4'], ['b7', 'b5'], ['a4', 'b5'], ['a7', 'a6'], ['b5', 'a6'],
                            ['c8', 'b7'], ['a6', 'b7'], ['b8', 'c6']]) await drag(from, to);
  check('a whole game can be played by dragging', (await moves()) === '1. a4 b5 2. axb5 a6 3. bxa6 Bb7 4. axb7 Nc6', await moves());
  await drag('b7', 'a8');
  s = await state();
  check('a pawn dragged to the last rank opens the picker', s.promo !== null && s.promo[0] === 'b7' && s.promo[1] === 'a8'
    && !s.dragging && !(await moves()).includes('='));
  await drag('e1', 'e2');
  s = await state();
  check('nothing can be dragged while the picker is open (pressing elsewhere closes it)', s.promo === null && !s.dragging
    && !(await moves()).includes('Ke2'));
  await drag('b7', 'a8');
  await clickAt(await square('a8'));
  check('promotion to a queen after a drag', (await moves()).endsWith('5. bxa8=Q'), await moves());
  // against the computer: no dragging while it is thinking
  await key('q');
  await press('menuButtons', 'Play AI');
  await app(() => { const e = window.chessApp.engine; e.realSearch = e.search; e.search = () => new Promise(() => {}); });
  await drag('e2', 'e4');
  check('a drag plays your move against the computer', (await moves()) === '1. e4');
  await drag('e7', 'e5');
  s = await state();
  const afterTheirs = await moves();
  await drag('d2', 'd4');
  const afterMine = await moves();
  s = await state();
  check("nothing can be dragged on the computer's turn", afterTheirs === '1. e4' && afterMine === '1. e4'
    && s.dragFrom === '' && !s.dragging && s.selected === '');
  await app(() => { const e = window.chessApp.engine; e.search = e.realSearch; delete e.realSearch; window.chessApp.cancelAI(); });
  await page.waitForFunction(() => window.chessApp.new.moveLog.length === 2, null, { timeout: 20000 });
  await drag('d2', 'd4');
  check('and once it has answered, you can drag again', /^1\. e4 \S+ 2\. d4$/.test(await moves()), await moves());
  await page.waitForFunction(() => window.chessApp.new.moveLog.length === 4, null, { timeout: 20000 });
  await press('barButtons', 'Resign'); await press('barButtons', 'Resign');
  await drag('g1', 'f3');
  s = await state();
  check('nothing can be dragged once the game is over', s.ended && s.dragFrom === ''
    && (await app(() => window.chessApp.new.moveLog.length)) === 4);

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
  await drag('d2', 'd4');
  s = await state();
  check('nothing can be dragged in a review', s.reviewing && s.dragFrom === '' && !s.dragging
    && (await app(() => window.chessApp.reviewIndex)) === 6);
  // Saving from the review: the whole game, wherever it is stepped to, once
  const savedBefore = await app(() => ChessModel.saves.list().length);
  await press('reviewButtons', 'Save');
  let saved = await app(() => ChessModel.saves.list().map((x) => `${x.moves} ${x.result}`));
  check('Save in a review saves the whole game', (await state()).toast === 'Game saved'
    && saved.length === savedBefore + 1 && saved[0] === '7 1-0' && (await app(() => window.chessApp.reviewIndex)) === 6,
    JSON.stringify(saved));
  await key('s');
  check('saving again updates the same save', (await app(() => ChessModel.saves.list().length)) === savedBefore + 1);
  await key('Home'); await key(' ');
  await wait(1300);
  check('Space plays the game back', (await app(() => window.chessApp.reviewIndex)) >= 1);
  await press('reviewButtons', 'Exit');
  check('Exit returns to the title screen', (await state()).menu);
  await press('menuButtons', 'Saved Games');
  await press('saveButtons', 'Review');
  await wait(100);
  await key('s');
  check('a game reviewed from Saved Games is not saved twice', (await state()).toast === 'This game is already in Saved Games'
    && (await app(() => ChessModel.saves.list().length)) === savedBefore + 1);
  await app(() => { const first = ChessModel.saves.list()[0]; ChessModel.saves.remove(first.path); });
  await press('reviewButtons', 'Exit');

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
  await clockTo('Clock: off');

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
  // dragging with a finger: touch down on the pawn, slide, lift
  const finger = await phone.newCDPSession(touch);
  const touchAt = async (type, point) => {
    await finger.send('Input.dispatchTouchEvent', { type, touchPoints: point ? [{ x: point[0], y: point[1] }] : [] });
    await touch.waitForTimeout(80);
  };
  const from = await toPage(await cell('e7')), to = await toPage(await cell('e5'));
  await touchAt('touchStart', from);
  await touchAt('touchMove', [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2]);
  await touchAt('touchMove', to);
  const lifted = await css(() => ({ dragging: window.chessApp.dragging, from: window.chessApp.dragFrom,
                                    scrolled: window.scrollX + window.scrollY }));
  check('a finger drags a piece too, and the page does not scroll', lifted.dragging && lifted.from === 'e7' && lifted.scrolled === 0,
    JSON.stringify(lifted));
  await touchAt('touchEnd');
  check('lifting the finger plays the move', (await css(() => window.chessApp.new.moveText())) === '1. e4 e5');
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
