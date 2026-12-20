// The web version's other screens, added to App (app.js): the title screen
// with its demo game and AI level dial, Saved Games, and Game Review. They
// mirror ui_menu.py, ui_saves.py and ui_review.py of the desktop game.
'use strict';

Object.assign(App.prototype, {

  // ══ Title screen ══════════════════════════════════════════════════════

  // Big board filling the window, and a shade that darkens toward the lower
  // right so the menu text stands out
  makeMenuBackground(w, h) {
    this.menuSquare = Math.ceil(Math.max(w, h) / 8);
    this.menuPieces = this.pieces(fl(this.menuSquare * 4 / 5));
    this.menuShade = makeCanvas(w, h);
    const ctx = this.menuShade.getContext('2d');
    const pixels = ctx.createImageData(w, h);
    const across = [], down = [];
    for (let x = 0; x < w; x++) across.push(fl(95 + 120 * Math.pow(x / w, 1.6)) / 255);   // darker to the right...
    for (let y = 0; y < h; y++) down.push(fl(90 * Math.pow(y / h, 2)) / 255);            // ...and toward the bottom
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const at = (y * w + x) * 4;
        pixels.data[at] = 15; pixels.data[at + 1] = 9; pixels.data[at + 2] = 5;
        pixels.data[at + 3] = Math.round(255 * (down[y] + across[x] * (1 - down[y])));
      }
    }
    ctx.putImageData(pixels, 0, 0);
  },

  // The demo game: the Easy AI plays itself, one move a second
  drawMenuBackground(dtMs) {
    this.demoTimer += dtMs;
    if (this.demoTimer >= 1100) {
      this.demoTimer = 0;
      const over = this.demo.result() !== '*' || this.demo.moveLog.length >= 120;
      const limits = Object.assign({ seed: randomSeed() }, levelLimits(LEVEL_FOR_DEPTH[1]));
      const move = over ? null : this.searchNow(this.demo, limits);
      if (move && move.start) {
        this.demo.move(move.start, move.end, move.promotion);
      } else {
        this.demo.free();
        this.demo = new Game();   // game finished: start a new one
      }
    }
    const sq = this.menuSquare;
    const ox = fl((this.width - sq * 8) / 2), oy = fl((this.height - sq * 8) / 2);
    const log = this.demo.moveLog;
    const last = log.length ? [log[log.length - 1].start, log[log.length - 1].end] : [];
    const cent = fl((sq - fl(sq * 4 / 5)) / 2);
    const cells = this.demo.cells;
    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) {
        const x = ox + c * sq, y = oy + r * sq;
        this.paint.rect((r + c) % 2 ? BLACK : WHITE, x, y, sq, sq);
        if (last.includes('abcdefgh'[c] + (8 - r))) this.paint.rect([255, 255, 51, 90], x, y, sq, sq);
        const piece = cells[r * 8 + c];
        if (piece !== ' ') this.paint.blit(this.menuPieces[piece], x + cent, y + cent);
      }
    }
    this.paint.blit(this.menuShade, 0, 0);
  },

  shadowText(font, text, colour, x, y) {
    this.paint.blit(font.render(text, [10, 6, 3]), x + 3, y + 3);
    const surf = font.render(text, colour);
    this.paint.blit(surf, x, y);
    return surf;
  },

  // Right-aligned menu item; on hover it turns gold and slides left with a
  // little arrow. Returns true when clicked.
  cornerButton(label, right, y) {
    const [w, h] = this.text.size(label);
    const hit = new Rect(right - w - h, y, w + h, h);
    const hover = hit.contains(this.mouse.x, this.mouse.y);
    const x = right - w - (hover ? fl(h / 3) : 0);
    this.shadowText(this.text, label, hover ? [255, 205, 80] : [245, 235, 220], x, y);
    if (hover) {
      const a = fl(h / 4), mid = y + fl(h / 2);
      this.paint.polygon([255, 205, 80], [[x - a * 2, mid - a], [x - a * 2, mid + a], [x - fl(a / 2), mid]]);
    }
    this.menuButtons[label] = hit;
    return hover && this.click;
  },

  menu(dtMs = 16) {
    this.drawMenuBackground(dtMs);
    const margin = Math.max(16, fl(this.width / 22));
    this.menuButtons = {};   // label -> rect, for tests

    // Title, top left
    const title = this.shadowText(this.titleFont, 'Chess', [255, 240, 215], margin, margin);
    this.shadowText(this.small, 'Play the AI - review your games', [225, 205, 175],
      margin + 4, margin + title.height + 4);

    // Main buttons, stacked up from the lower right corner
    const options = [['Play AI', 'ai'], ['2 Player', '2p'], ['Saved Games', 'saves']];
    const lineH = this.text.getHeight();
    const gap = Math.min(fl(lineH * 13 / 10), fl((this.height - margin * 3 - title.height) / options.length));
    let y = this.height - margin - lineH - gap * (options.length - 1);
    for (const [label, action] of options) {
      if (this.cornerButton(label, this.width - margin, y)) {
        this.click = false;
        if (action === 'saves') {
          this.openSaves();
        } else {
          this.aiOn = action === 'ai';   // at the level the dial shows
          this.newGame();
          this.m = false;
        }
      }
      y += gap;
    }

    // Settings, lower left: small switches you click to change
    // [what it says now, what a click does, everything it can say]
    const settings = [[this.side ? 'Play as White' : 'Play as Black', 'side', ['Play as White', 'Play as Black']],
                      [clockLabel(CLOCK_CHOICES[this.clockSetting]), 'clock', CLOCK_CHOICES.map(clockLabel)],
                      [this.flip ? 'Flip board: on' : 'Flip board: off', 'flip', ['Flip board: on', 'Flip board: off']],
                      [this.sounds.enabled ? 'Sound: on' : 'Sound: off', 'sound', ['Sound: on', 'Sound: off']]];
    y = this.height - margin;
    const mainButtons = Object.values(this.menuButtons);
    for (const [label, action, wordings] of settings.slice().reverse()) {
      const text = this.renderText(label, [245, 235, 220]);
      const pad = fl(text.height / 2);
      const rect = new Rect(margin, y - text.height - pad * 2, text.width + pad * 2, text.height + pad);
      // A wide game-mode button (e.g. "Saved Games") can reach this far left:
      // move the switch up until it's clear of it. Room is kept for the
      // switch's widest wording, so clicking it never makes the others jump.
      const widest = Math.max(...wordings.map((w) => this.renderText(w, [245, 235, 220]).width));
      const room = new Rect(rect.x, rect.y, widest + pad * 2, rect.h);
      while (room.y > 0 && mainButtons.some((button) => room.inflated(pad * 2, 0).collides(button))) room.y -= 4;
      rect.y = room.y;
      const hover = rect.contains(this.mouse.x, this.mouse.y);
      this.paint.rect(hover ? [255, 205, 80, 70] : [0, 0, 0, 110], rect.x, rect.y, rect.w, rect.h, fl(rect.h / 2));
      this.paint.blit(text, rect.x + pad, rect.y + fl(pad / 2));
      this.menuButtons[label] = rect;
      if (hover && this.click) {
        this.click = false;
        if (action === 'side') this.side = !this.side;
        else if (action === 'flip') this.flip = !this.flip;
        else if (action === 'sound') {
          this.sounds.enabled = !this.sounds.enabled;
          this.sounds.play('move');   // so you hear what you switched on
        } else this.clockSetting = (this.clockSetting + 1) % CLOCK_CHOICES.length;
      }
      y = rect.y - fl(pad / 2);
    }
    this.levelDial(margin, y);
  },

  // The AI difficulty dial: a knob with a mark per level, 1 (bottom left) round to the last
  // (bottom right). Click or drag around it to turn it; the mouse wheel and
  // the left/right arrow keys turn it a step.
  levelDial(left, bottom) {
    const r = Math.max(26, fl(this.square * 11 / 20));
    const cx = left + r + 6, cy = bottom - r - 10;
    const gold = [255, 205, 80], pale = [245, 235, 220], dark = [20, 13, 8];
    const mx = this.mouse.x, my = this.mouse.y;
    // 225 degrees (bottom left) clockwise round to -45 (bottom right)
    const angle = (level) => (225 - (level - 1) * 270 / (MAX_LEVEL - 1)) * Math.PI / 180;

    const rect = new Rect(cx - r - 8, cy - r - 8, 2 * r + 16, 2 * r + 16);
    this.menuButtons['AI level'] = rect;
    this.dialMarks = {};   // level -> point on the rim, for tests
    const distance = Math.hypot(mx - cx, my - cy);
    const hover = distance <= r + 10;
    // Turn it: point at the mark nearest the mouse while the button is down
    if (hover && this.mouse.down && distance > r * 0.25) {
      const pointed = Math.atan2(cy - my, mx - cx);
      let best = MIN_LEVEL, smallest = Infinity;
      for (let level = MIN_LEVEL; level <= MAX_LEVEL; level++) {
        const off = Math.abs(Math.atan2(Math.sin(pointed - angle(level)), Math.cos(pointed - angle(level))));
        if (off < smallest) { smallest = off; best = level; }
      }
      this.setLevel(best);
      this.click = false;
    }

    this.paint.circle([0, 0, 0, 150], cx, cy, r + 8);
    const knob = fl(r * 7 / 10);
    this.paint.circle(hover ? [120, 85, 55] : [95, 66, 45], cx, cy, knob);
    this.paint.ring(dark, cx, cy, knob, 2);
    for (let level = MIN_LEVEL; level <= MAX_LEVEL; level++) {
      const a = angle(level);
      const x = Math.round(cx + Math.cos(a) * r), y = Math.round(cy - Math.sin(a) * r);
      this.dialMarks[level] = [x, y];
      this.paint.circle(level <= this.aiLevel ? gold : [110, 95, 80], x, y,
        level === this.aiLevel ? Math.max(3, fl(r / 9)) : Math.max(2, fl(r / 13)));
    }
    const a = angle(this.aiLevel);   // the pointer
    this.paint.lines(gold, [[cx, cy], [Math.round(cx + Math.cos(a) * r * 0.62), Math.round(cy - Math.sin(a) * r * 0.62)]],
      Math.max(3, fl(r / 9)));
    this.paint.circle(dark, cx, cy, Math.max(3, fl(r / 8)));

    const tx = rect.right + 6;
    // The level, and the rating it plays at
    this.shadowText(this.small, `AI level ${this.aiLevel}`, [225, 205, 175], tx, cy - this.medium.getHeight());
    this.shadowText(this.medium, `${levelElo(this.aiLevel)} Elo`, pale, tx, cy);
  },

  // ══ Saved games ═══════════════════════════════════════════════════════

  playerNames() {
    if (this.aiDepth === 0) return ['White', 'Black'];
    const computer = `Computer (level ${this.aiLevel})`;
    return this.side ? ['Player', computer] : [computer, 'Player'];
  },

  // Save this game. The first save makes a new entry in the saved-games list;
  // saving again later updates that same entry.
  // What a save records besides the moves: the result if the game ended
  // without mate, the players, the AI's level, the clocks
  saveDetails() {
    const [white, black] = this.playerNames();
    const clocks = [this.timeLeft.true, this.timeLeft.false];
    const limit = clocks[0] !== null ? CLOCK_CHOICES[this.clockSetting] : null;   // [seconds, increment]
    return [this.forcedResult, white, black, this.aiDepth, this.side, limit, clocks, this.aiLevel];
  },

  save() {
    try {
      this.saveFile = ChessModel.saves.save(this.new, this.saveFile, this.saveDetails());
      this.toast('Game saved');
    } catch (error) {
      this.toast("Couldn't save in this browser");
    }
  },

  load() { this.openSaves(); },

  // Resume a saved game with its AI level, side and clocks
  continueSave(info) {
    if (!info) return;
    let loaded;
    try {
      [loaded, info] = ChessModel.saves.load(info.path);
    } catch (error) {
      this.toast("Couldn't load that game", 4000);
      return;
    }
    this.resumeGame(loaded, info);
    this.saveFile = info.path;
    // A game that was resigned / lost on time ends without mate on the board
    const result = loaded.loadedResult;
    if (['1-0', '0-1', '1/2-1/2'].includes(result) && loaded.result() === '*') {
      this.endGame({ '1-0': 'White wins', '0-1': 'Black wins', '1/2-1/2': 'Draw' }[result], 'result of the saved game', result);
    }
    this.toast('Game loaded');
  },

  // Put a loaded game on the board, with its AI level, side and clocks
  resumeGame(loaded, info) {
    this.aiDepth = info.mode;
    this.side = info.playerWhite;
    if (info.level) this.setLevel(info.level);
    const control = info.timeControl;   // [seconds, increment] or null
    const choice = CLOCK_CHOICES.findIndex((c) => (c === null ? control === null : control !== null && c[0] === control[0] && c[1] === control[1]));
    if (choice >= 0) this.clockSetting = choice;
    this.newGame();
    this.setGame(loaded);
    const clocks = info.clocks;
    this.timeLeft = clocks ? { true: clocks[0], false: clocks[1] } : { true: null, false: null };
    this.lastMoves = loaded.moveLog.length;
    this.clockAt = { [this.lastMoves]: Object.assign({}, this.timeLeft) };
    this.browsing = false;
    this.m = false;
  },

  openSaves() {
    this.browsing = true;
    this.refreshSaves();
    this.saveSel = 0;
    this.saveScroll = 0;
  },

  refreshSaves() {
    try {
      this.saves = ChessModel.saves.list();
    } catch (error) {
      this.saves = [];
      this.toast("Couldn't read saved games in this browser");
    }
    this.saveSel = Math.max(0, Math.min(this.saveSel, this.saves.length - 1));
  },

  closeSaves() { this.browsing = false; },
  selectedSave() { return this.saves[this.saveSel] || null; },

  reviewSave() {
    const info = this.selectedSave();
    if (!info) return;
    let loaded;
    try {
      [loaded] = ChessModel.saves.load(info.path);
    } catch (error) {
      this.toast("Couldn't load that game", 4000);
      return;
    }
    let result = loaded.result();
    if (result === '*' && loaded.loadedResult) result = loaded.loadedResult;
    this.browsing = false;
    const moves = loaded.moveLog.map((m) => [m.start, m.end, m.promotion]);
    loaded.free();
    this.startReview(moves, result, { savedAs: info.path, fromSaves: true });
  },

  // Delete the selected save - the first press asks for confirmation
  deleteSave() {
    const info = this.selectedSave();
    if (!info) return;
    const now = this.now();
    const [armedPath, until] = this.confirmDelete;
    if (armedPath !== info.path || now > until) {
      this.confirmDelete = [info.path, now + 3000];
      this.toast('Press Delete again to delete this game', 3000);
      return;
    }
    this.confirmDelete = [null, 0];
    try {
      ChessModel.saves.remove(info.path);
      if (this.saveFile === info.path) this.saveFile = null;   // the current game will save as a new one
      this.toast('Game deleted');
    } catch (error) {
      this.toast("Couldn't delete that game");
    }
    this.refreshSaves();
  },

  moveSaveSelection(step) {
    if (this.saves.length) this.saveSel = Math.max(0, Math.min(this.saves.length - 1, this.saveSel + step));
  },

  // List of saved games: when, who, how far, result - and what to do with one
  drawSaves() {
    this.paint.rect(WHITE, 0, 0, this.width, this.height);
    const brown = [84, 54, 36], light = [240, 225, 200];
    const pad = Math.max(10, fl(this.width / 40));
    const title = this.text.render('Saved Games', brown);
    this.paint.blit(title, fl((this.width - title.width) / 2), pad);
    const top = pad * 2 + title.height;
    const mx = this.mouse.x, my = this.mouse.y;

    // Buttons along the bottom
    const selected = this.selectedSave();
    const armed = selected !== null && this.confirmDelete[0] === selected.path && this.now() < this.confirmDelete[1];
    const buttons = [['Continue', () => this.continueSave(this.selectedSave()), true],
                     ['Review', () => this.reviewSave(), true],
                     [armed ? 'Confirm' : 'Delete', () => this.deleteSave(), true],
                     ['Back', () => this.closeSaves(), false]];
    let bpad = fl(this.square / 5), gap = fl(this.square / 5), surfs, widths;
    for (const font of [this.medium, this.small]) {   // smaller text if the buttons don't fit
      surfs = buttons.map((b) => font.render(b[0], light));
      widths = surfs.map((s) => s.width + bpad * 2);
      if (widths.reduce((a, b) => a + b, 0) + gap * (buttons.length - 1) <= this.width - pad * 2) break;
      bpad = Math.max(6, fl(bpad / 2));
      gap = Math.max(6, fl(gap / 2));
    }
    const bh = surfs[0].height + bpad;
    let bx = fl((this.width - widths.reduce((a, b) => a + b, 0) - gap * (buttons.length - 1)) / 2);
    const by = this.height - pad - bh;
    this.saveButtonsTop = by;   // messages are shown just above the buttons
    this.saveButtons = {};      // label -> rect, for tests
    buttons.forEach(([label, action, needsSave], i) => {
      const disabled = needsSave && !this.saves.length;
      const rect = new Rect(bx, by, widths[i], bh);
      this.saveButtons[label] = rect;
      const hover = rect.contains(mx, my) && !disabled;
      const fill = label === 'Confirm' ? [150, 60, 45] : hover ? [110, 78, 52] : brown;
      this.paint.rect(disabled ? [190, 170, 145] : fill, rect.x, rect.y, rect.w, rect.h, 6);
      this.paint.blit(surfs[i], bx + bpad, by + fl(bpad / 2));
      if (hover && this.click) {
        this.click = false;
        action();
      }
      bx += widths[i] + gap;
    });

    // The list
    const listTop = top, listBottom = by - pad;
    const smallH = this.small.getHeight();
    const rowH = smallH * 2 + 18;
    const visible = Math.max(1, fl((listBottom - listTop) / rowH));
    this.saveRows = {};   // index -> rect, for tests
    if (!this.saves.length) {
      let y = listTop + rowH;
      for (const line of ['No saved games yet', 'Press S during a game to save']) {
        const msg = this.small.render(line, brown);
        this.paint.blit(msg, fl((this.width - msg.width) / 2), y);
        y += msg.height + 8;
      }
      return;
    }
    // keep the selection on screen
    this.saveScroll = Math.max(0, Math.min(this.saveScroll, this.saves.length - visible));
    if (this.saveSel < this.saveScroll) this.saveScroll = this.saveSel;
    else if (this.saveSel >= this.saveScroll + visible) this.saveScroll = this.saveSel - visible + 1;
    this.saves.slice(this.saveScroll, this.saveScroll + visible).forEach((info, row) => {
      const i = this.saveScroll + row;
      const rect = new Rect(pad, listTop + row * rowH, this.width - pad * 2, rowH - 6);
      this.saveRows[i] = rect;
      const hover = rect.contains(mx, my);
      const isSelected = i === this.saveSel;
      this.paint.rect(isSelected ? [255, 244, 220] : hover ? [246, 232, 205] : [238, 218, 182],
        rect.x, rect.y, rect.w, rect.h, 6);
      if (isSelected) this.paint.outline(brown, rect.x, rect.y, rect.w, rect.h, 2, 6);
      if (hover && this.click) {
        this.click = false;
        this.saveSel = i;
      }
      this.paint.blit(this.renderText(info.when(), brown), rect.x + 10, rect.y + 6);
      const res = this.small.render(info.resultText(), info.result === '*' ? [60, 120, 40] : brown);
      this.paint.blit(res, rect.right - 10 - res.width, rect.y + 6);
      // (the pixel font can't draw brackets or commas)
      const plain = info.describe().replace(/[()]/g, '').replace(/,/g, ' -');
      this.paint.blit(this.small.render(plain, [130, 100, 75]), rect.x + 10, rect.y + 8 + smallH);
    });
    if (this.saves.length > visible) {   // simple scrollbar
      const trackH = visible * rowH;
      const barH = Math.max(20, fl(trackH * visible / this.saves.length));
      const barY = listTop + fl((trackH - barH) * this.saveScroll / Math.max(1, this.saves.length - visible));
      this.paint.rect([190, 170, 145], this.width - fl(pad / 2) - 3, barY, 4, barH, 2);
    }
  },

  // ══ Game Review ═══════════════════════════════════════════════════════

  // Review the game that just ended
  reviewCurrent() {
    const moves = this.new.moveLog.map((m) => [m.start, m.end, m.promotion]);
    this.startReview(moves, this.forcedResult || this.new.result(),
      { savedAs: this.saveFile, details: this.saveDetails() });
  },

  // Show a game move by move, grading every move in the background.
  // save: {savedAs: the saved game it is in, details: who played and how (see
  // saveDetails), fromSaves: opened from Saved Games}
  startReview(moves, result = '*', save = {}) {
    this.cancelAI();
    this.clearSelection();
    const board = new Game();
    for (const [start, end, promotion] of moves) board.move(start, end, promotion);
    while (board.back()) { /* start at the beginning; forward() replays */ }
    this.setGame(board);
    this.m = false;
    this.gameEnded = false;
    this.gameOverText = null;
    this.reviewing = true;
    this.reviewMoves = moves;
    this.reviewResults = [];
    this.reviewResultText = result;
    this.reviewSaveFile = save.savedAs || null;
    this.reviewSaveDetails = save.details || null;
    this.reviewFromSaves = !!save.fromSaves;
    this.reviewPlaying = false;
    this.reviewTimer = 0;
    const token = ++this.reviewToken;
    const ask = (game, depth) => this.engine.search(game.engineMoves(), game.fen(), { max_depth: depth })
      .then((answer) => ({
        score: answer.ok ? answer.score : 0,
        best: answer.ok && answer.from >= 0
          ? { start: ChessModel.squareName(answer.from), end: ChessModel.squareName(answer.to),
              promotion: (answer.promotion || 'q').toUpperCase() }
          : null,
      }));
    ChessModel.reviewMoves(moves, ask, (review) => this.reviewResults.push(review), () => token !== this.reviewToken);
  },

  // Save the game under review - the whole game, wherever it is stepped to. A
  // game opened from Saved Games is already there; a game reviewed after it
  // ended is saved (or its earlier save brought up to date).
  saveReview() {
    if (this.reviewFromSaves && this.reviewSaveFile && ChessModel.saves.exists(this.reviewSaveFile)) {
      this.toast('This game is already in Saved Games');
      return;
    }
    const board = new Game();
    try {
      for (const [start, end, promotion] of this.reviewMoves) board.move(start, end, promotion);
      const details = (this.reviewSaveDetails || [null, 'White', 'Black', 0, true, null, [null, null], null]).slice();
      if (['1-0', '0-1', '1/2-1/2'].includes(this.reviewResultText) && board.result() === '*') {
        details[0] = this.reviewResultText;   // resigned, out of time or agreed
      }
      this.reviewSaveFile = ChessModel.saves.save(board, this.reviewSaveFile, details);
      this.saveFile = this.reviewSaveFile;
      this.toast('Game saved');
    } catch (error) {
      this.toast("Couldn't save in this browser");
    } finally {
      board.free();
    }
  },

  stopReview() {
    if (this.reviewing) {
      this.reviewing = false;
      this.reviewToken++;   // tells the analysis to stop
      this.reviewPlaying = false;
    }
  },

  reviewStep(n) {
    for (let i = 0; i < Math.abs(n); i++) {
      if (!(n > 0 ? this.new.forward() : this.new.back())) break;
    }
    this.reviewTimer = 0;
  },

  reviewJump(toEnd) {
    while (toEnd ? this.new.forward() : this.new.back()) { /* all the way */ }
    this.reviewPlaying = false;
  },

  reviewTogglePlay() {
    if (this.reviewIndex >= this.reviewMoves.length) this.reviewJump(false);   // at the end: play again from the start
    this.reviewPlaying = !this.reviewPlaying;
    this.reviewTimer = 0;
  },

  updateReviewPlayback(dtMs) {
    if (!this.reviewPlaying) return;
    this.reviewTimer += dtMs;
    if (this.reviewTimer >= 1000) {   // one move per second
      this.reviewTimer = 0;
      this.new.forward();
    }
    if (this.reviewIndex >= this.reviewMoves.length) this.reviewPlaying = false;   // reached the end
  },

  // Grade of the move just played on the board, if analysed yet
  currentReview() {
    const i = this.reviewIndex - 1;
    return i >= 0 && i < this.reviewResults.length ? this.reviewResults[i] : null;
  },

  currentEval() {
    if (this.reviewIndex === 0) return this.reviewResults.length ? this.reviewResults[0].evalBefore : null;
    const r = this.currentReview();
    return r ? r.evalAfter : null;
  },

  // Arrow between two squares, like chess.com's best-move hint
  drawArrow(start, end, vs, colour) {
    const sq = this.square;
    let [x1, y1] = this.squarePixel(start, vs), [x2, y2] = this.squarePixel(end, vs);
    x1 += sq / 2; y1 += sq / 2; x2 += sq / 2; y2 += sq / 2;
    const angle = Math.atan2(y2 - y1, x2 - x1);
    const head = sq * 0.38, width = Math.max(4, fl(sq / 6));
    const bx = x2 - head * Math.cos(angle), by = y2 - head * Math.sin(angle);
    // Drawn solid on a spare picture, then laid over see-through, so the shaft
    // and the head don't show through each other
    const ctx = this.layer.getContext('2d');
    ctx.clearRect(0, 0, this.layer.width, this.layer.height);
    const solid = new Painter(ctx);
    solid.lines(colour.slice(0, 3), [[x1, y1], [bx, by]], width);
    const side = head * 0.6;
    solid.polygon(colour.slice(0, 3), [[x2, y2],
      [bx + side * Math.sin(angle), by - side * Math.cos(angle)],
      [bx - side * Math.sin(angle), by + side * Math.cos(angle)]]);
    this.ctx.globalAlpha = colour[3] / 255;
    this.ctx.drawImage(this.layer, 0, 0);
    this.ctx.globalAlpha = 1;
  },

  // Coloured grade badge on the top-right corner of a square
  drawBadge(square, label, vs) {
    const [x, y] = this.squarePixel(square, vs);
    const r = Math.max(7, fl(this.square * 9 / 40));
    const cx = x + this.square - r + 2, cy = y + r - 2;
    const white = [255, 255, 255];
    this.paint.circle(white, cx, cy, r + 2);
    this.paint.circle(ChessModel.COLOURS[label], cx, cy, r);
    if (label === 'Best') {   // a star
      const points = [];
      for (let k = 0; k < 10; k++) {
        const rr = r * (k % 2 === 0 ? 0.72 : 0.32), a = -Math.PI / 2 + k * Math.PI / 5;
        points.push([cx + rr * Math.cos(a), cy + rr * Math.sin(a)]);
      }
      this.paint.polygon(white, points);
    } else if (label === 'Good') {   // a tick
      this.paint.lines(white, [[cx - r * 0.45, cy], [cx - r * 0.1, cy + r * 0.4], [cx + r * 0.5, cy - r * 0.4]],
        Math.max(2, fl(r / 3)));
    } else {
      const s = this.badgeFont.render({ Excellent: '!', Inaccuracy: '?!', Mistake: '?', Blunder: '??' }[label], white);
      this.paint.blit(s, cx - fl(s.width / 2), cy - fl(s.height / 2));
    }
  },

  drawReviewMarks() {
    const vs = this.viewSide(this.side);
    const r = this.currentReview();
    if (!r) return;
    const last = this.new.moveLog[this.new.moveLog.length - 1];
    if (r.label !== 'Best' && r.bestMove) this.drawArrow(r.bestMove[0], r.bestMove[1], vs, [129, 182, 76, 170]);
    this.drawBadge(last.end, r.label, vs);
  },

  // Accuracy and grade counts, shown on the starting position
  drawReviewSummary() {
    const done = this.reviewResults.length, total = this.reviewMoves.length;
    const sq = this.square, smallH = this.small.getHeight();
    const lh = smallH + 6;
    const rows = 2 + (done >= total ? ChessModel.LABELS.length + 1 : 1);
    const w = Math.min(this.size - fl(sq / 2), sq * 6), h = lh * rows + lh;
    const x0 = this.ox + fl((this.size - w) / 2), y0 = this.oy + fl((this.size - h) / 2);
    this.paint.rect([25, 16, 10, 225], x0, y0, w, h, fl(sq / 5));
    const title = this.medium.render('Game Review', [255, 255, 255]);
    this.paint.blit(title, x0 + fl((w - title.width) / 2), y0 + fl(lh / 2));
    let y = y0 + fl(lh / 2) + title.height + fl(lh / 2);
    const pad = fl(sq / 3);
    const colW = x0 + fl(w * 62 / 100), colB = x0 + fl(w * 82 / 100);

    const row = (name, wText, bText, colour = [235, 220, 200], dot = null) => {
      if (dot) this.paint.circle(dot, x0 + pad, y + fl(smallH / 2), 5);
      if (name) this.paint.blit(this.small.render(name, colour), x0 + pad + (dot ? 14 : 0), y);
      for (const [text, cx] of [[wText, colW], [bText, colB]]) {
        const t = this.small.render(text, colour);
        this.paint.blit(t, cx - fl(t.width / 2), y);
      }
    };

    if (done < total) {
      const s = this.small.render(`Analysing move ${done + 1} of ${total}...`, [235, 220, 200]);
      this.paint.blit(s, x0 + fl((w - s.width) / 2), y);
      y += lh;
      const barW = w - pad * 2;
      this.paint.rect([72, 48, 32], x0 + pad, y, barW, 8, 4);
      this.paint.rect([129, 182, 76], x0 + pad, y, fl(barW * done / Math.max(1, total)), 8, 4);
      return;
    }
    row('', 'White', 'Black', [255, 255, 255]);
    y += lh;
    const acc = [true, false].map((side) => ChessModel.accuracy(this.reviewResults, side));
    row('Accuracy', ...acc.map((a) => (a === null ? '-' : String(Math.round(a)))), [255, 255, 255]);
    y += lh;
    for (const [label, whiteCount, blackCount] of ChessModel.summary(this.reviewResults)) {
      row(label, String(whiteCount), String(blackCount), [235, 220, 200], ChessModel.COLOURS[label]);
      y += lh;
    }
  },

  // Move and grade on the left; Save, playback controls and Exit on the right
  reviewBar() {
    const y = this.oy + this.size;
    this.paint.rect(BAR_COLOUR, 0, y, this.width, this.bar);
    const pad = fl(this.bar / 3);
    const mx = this.mouse.x, my = this.mouse.y;

    // Evaluation strip along the top of the bar: White's share = their winning chance
    const ev = this.currentEval();
    const stripH = Math.max(3, fl(this.bar / 7));
    this.paint.rect([40, 40, 40], 0, y, this.width, stripH);
    if (ev !== null) this.paint.rect([240, 240, 240], 0, y, fl(this.width * ChessModel.winPercent(ev) / 100), stripH);
    const midY = y + stripH + fl((this.bar - stripH) / 2);

    // Exit button, right edge
    const surf = this.small.render('Exit', BAR_TEXT);
    const w = surf.width + pad;
    let x = this.width - pad - w;
    this.reviewButtons = {};
    let rect = new Rect(x, y + stripH + 3, w, this.bar - stripH - 6);
    this.reviewButtons.Exit = rect;
    let hover = rect.contains(mx, my);
    this.paint.rect(hover ? [95, 66, 45] : [72, 48, 32], rect.x, rect.y, rect.w, rect.h, 4);
    this.paint.blit(surf, x + fl(pad / 2), midY - fl(surf.height / 2));
    if (hover && this.click) {
      this.click = false;
      this.goToMenu();
    }

    // Playback controls, drawn as shapes (the pixel font has no arrows)
    const size = this.bar - stripH - 8;
    const controls = [['start', () => this.reviewJump(false)], ['back', () => this.reviewStep(-1)],
                      [this.reviewPlaying ? 'pause' : 'play', () => this.reviewTogglePlay()],
                      ['forward', () => this.reviewStep(1)], ['end', () => this.reviewJump(true)]];
    x -= pad + controls.length * (size + 4);
    // Save, left of the controls
    const saveText = this.small.render('Save', BAR_TEXT);
    const saveRect = new Rect(x - fl(pad / 2) - (saveText.width + pad), y + stripH + 3, saveText.width + pad, this.bar - stripH - 6);
    this.reviewButtons.Save = saveRect;
    hover = saveRect.contains(mx, my);
    this.paint.rect(hover ? [95, 66, 45] : [72, 48, 32], saveRect.x, saveRect.y, saveRect.w, saveRect.h, 4);
    this.paint.blit(saveText, saveRect.x + fl(pad / 2), midY - fl(saveText.height / 2));
    if (hover && this.click) {
      this.click = false;
      this.saveReview();
    }
    const controlsLeft = saveRect.x;
    for (const [kind, action] of controls) {
      rect = new Rect(x, midY - fl(size / 2), size, size);
      this.reviewButtons[kind] = rect;
      hover = rect.contains(mx, my);
      this.paint.rect(hover ? [95, 66, 45] : [72, 48, 32], rect.x, rect.y, rect.w, rect.h, 4);
      this.drawControl(kind, rect);
      if (hover && this.click) {
        this.click = false;
        action();
      }
      x += size + 4;
    }

    // Left: "12. Nf3  Mistake  0.4", or progress while still analysing
    const i = this.reviewIndex;
    const r = this.currentReview();
    const parts = [];
    if (i === 0) {
      parts.push(['Start', BAR_TEXT]);
    } else {
      const san = this.new.moveLog[i - 1].san;
      const num = `${fl((i + 1) / 2)}${i % 2 ? '.' : '...'}`;
      parts.push([`${num} ${san.replace(/[+#=]/g, '')}`, BAR_TEXT]);
      parts.push(r ? [r.label, ChessModel.COLOURS[r.label]] : ['analysing', BAR_DIM]);
    }
    if (ev !== null) parts.push([ChessModel.evalText(ev), BAR_DIM]);
    if (i === this.reviewMoves.length && !['*', ''].includes(this.reviewResultText)) {
      parts.push([this.reviewResultText, BAR_TEXT]);
    }
    x = pad;
    for (const [text, colour] of parts) {
      const s = this.small.render(text, colour);
      if (x + s.width > controlsLeft - pad) break;
      this.paint.blit(s, x, midY - fl(s.height / 2));
      x += s.width + pad;
    }
  },

  drawControl(kind, rect) {
    const c = BAR_TEXT;
    const [cx, cy] = rect.centre;
    const s = rect.w * 0.28;
    const tri = (x, d) => [[x - d * s * 0.7, cy - s], [x - d * s * 0.7, cy + s], [x + d * s * 0.7, cy]];
    if (kind === 'play') {
      this.paint.polygon(c, tri(cx, 1));
    } else if (kind === 'pause') {
      for (const dx of [-s * 0.5, s * 0.5]) this.paint.rect(c, cx + dx - s * 0.25, cy - s, s * 0.5, s * 2);
    } else if (kind === 'forward' || kind === 'back') {
      this.paint.polygon(c, tri(cx, kind === 'forward' ? 1 : -1));
    } else {   // jump to start / end: triangle plus a bar
      const d = kind === 'end' ? 1 : -1;
      this.paint.polygon(c, tri(cx - d * s * 0.3, d));
      this.paint.rect(c, cx + d * s * 0.6 - s * 0.15, cy - s, s * 0.3, s * 2);
    }
  },
});

// ══ The panel under the board (tall screens, e.g. a phone held upright) ════
// The desktop game leaves this space empty. Here it holds what a phone has no
// keys for - undo, redo, flip, sound, menu - and the list of moves.

Object.assign(App.prototype, {

  // Top and height of the free space under the status bar; null if there isn't enough
  panelArea() {
    const top = this.oy + this.size + this.bar;
    const height = this.height - top;
    return height >= this.bar * 3 ? [top, height] : null;
  },

  drawPanel() {
    this.panelButtons = {};
    this.panelMoves = {};   // move number (1 = White's first) -> rect, for taps and tests
    const area = this.panelArea();
    if (!area) return;
    const [top, height] = area;
    const pad = fl(this.bar / 3);
    const mx = this.mouse.x, my = this.mouse.y;
    const smallH = this.small.getHeight();
    this.paint.rect([40, 26, 17], 0, top, this.width, height);

    // Buttons: the things the keyboard does on a computer
    const side = this.side;
    const buttons = this.reviewing
      ? [['Save', () => this.saveReview(), false], ['Sound', () => this.toggleSound(), false],
         ['Menu', () => this.goToMenu(), false]]
      : [['Undo', () => this.undo(side), !this.new.moveLog.length],
         ['Redo', () => this.redo(side), !this.new.redoStack.length],
         ['Flip', () => this.toggleFlip(), this.aiDepth !== 0],
         ['Sound', () => this.toggleSound(), false],
         ['Menu', () => this.goToMenu(), false]];
    const bh = this.bar - 4;
    const gap = fl(pad / 2);
    const widths = buttons.map(([label]) => this.small.size(label)[0] + pad * 2);
    // spread evenly when they fit, as they do on a phone
    const spare = this.width - pad * 2 - widths.reduce((a, b) => a + b, 0) - gap * (buttons.length - 1);
    const grow = spare > 0 ? Math.min(fl(spare / buttons.length), pad * 2) : 0;
    let x = pad, y = top + pad;
    buttons.forEach(([label, action, disabled], i) => {
      const rect = new Rect(x, y, widths[i] + grow, bh);
      this.panelButtons[label] = rect;
      const hover = rect.contains(mx, my) && !disabled;
      this.paint.rect(hover ? [95, 66, 45] : [72, 48, 32], rect.x, rect.y, rect.w, rect.h, 4);
      const on = label !== 'Sound' || this.sounds.enabled;
      const surf = this.small.render(label, disabled || !on ? BAR_DIM : BAR_TEXT);
      this.paint.blit(surf, rect.x + fl((rect.w - surf.width) / 2), rect.y + fl((rect.h - surf.height) / 2));
      if (hover && this.click) {
        this.click = false;
        action();
      }
      x += rect.w + gap;
    });
    y += bh + pad;

    // The opening's name, once the game has one
    const opening = this.openingName();
    if (opening && y + smallH <= top + height) {
      const plain = opening.replace(/[(),:]/g, '');   // the pixel font can't draw those
      const surf = this.small.render(plain, [255, 205, 80]);
      if (surf.width <= this.width - pad * 2) {
        this.paint.blit(surf, pad, y);
        y += smallH + pad;
      }
    }

    // The moves: "1. e4 e5" across and down, the latest one lit; in a review
    // the whole game is listed, mistakes in their colours, and a tap jumps there
    const played = this.new.moveLog, later = this.new.redoStack.slice().reverse();
    const all = this.reviewing ? played.concat(later) : played;
    if (!all.length) return;
    const current = played.length;   // moves on the board
    const rowH = smallH + 8;
    const numberW = this.small.size(`${fl((all.length + 1) / 2)}.`)[0] + fl(pad / 2);
    const moveW = Math.max(this.small.size('Nxe4+')[0], ...all.map((m) => this.small.size(m.san)[0])) + pad;
    const pairW = numberW + moveW * 2;
    const columns = Math.max(1, fl((this.width - pad * 2) / pairW));
    const pairs = Math.ceil(all.length / 2);
    const rows = Math.ceil(pairs / columns);
    const visible = Math.max(1, fl((top + height - y - fl(pad / 2)) / rowH));
    // keep the latest move (in a review: the move on the board) in view
    const currentRow = fl(Math.max(0, fl((Math.max(current, 1) - 1) / 2)) / columns);
    const firstRow = Math.max(0, Math.min(rows - visible, currentRow - visible + 1));
    for (let pair = firstRow * columns; pair < Math.min(pairs, (firstRow + visible) * columns); pair++) {
      const px = pad + (pair % columns) * pairW;
      const py = y + (fl(pair / columns) - firstRow) * rowH;
      this.paint.blit(this.small.render(`${pair + 1}.`, BAR_DIM), px, py + 4);
      for (let half = 0; half < 2; half++) {
        const number = pair * 2 + half + 1;   // 1 = White's first move
        const move = all[number - 1];
        if (!move) continue;
        const rect = new Rect(px + numberW + half * moveW - fl(pad / 3), py, moveW, rowH);
        this.panelMoves[number] = rect;
        if (number === current) this.paint.rect([95, 66, 45], rect.x, rect.y, rect.w - fl(pad / 3), rect.h, 4);
        let colour = number <= current ? BAR_TEXT : BAR_DIM;
        const review = this.reviewing ? this.reviewResults[number - 1] : null;
        if (review && ['Inaccuracy', 'Mistake', 'Blunder'].includes(review.label)) colour = ChessModel.COLOURS[review.label];
        if (number === current && !review) colour = [255, 255, 255];
        this.paint.blit(this.small.render(move.san.replace(/[()]/g, ''), colour), rect.x + fl(pad / 3), py + 4);
        if (this.reviewing && this.click && rect.contains(mx, my)) {
          this.click = false;
          this.reviewPlaying = false;
          this.reviewStep(number - current);
        }
      }
    }
  },

  toggleSound() {
    this.sounds.enabled = !this.sounds.enabled;
    this.sounds.play('move');   // so you hear what you switched on
    this.toast(this.sounds.enabled ? 'Sound: on' : 'Sound: off', 1500);
  },

  toggleFlip() {
    if (this.aiDepth !== 0) return;
    this.flip = !this.flip;
    this.toast(this.flip ? 'Flip board: on' : 'Flip board: off', 1500);
  },
});

// ══ Carrying the game over to a new browser tab ═══════════════════════════
// The site the game is shown on has a button that opens it in a new tab, which
// starts the game from nothing. So:
// - while it runs, the game keeps its whole current state in localStorage under
//   'chess-live' (autosave, called every frame, writes only when something changed);
// - the site's button writes the time (Date.now()) to 'resume:' + the page's
//   path. A game that starts and finds that stamp less than a minute old removes
//   it and carries on from 'chess-live' instead of showing the menu.
//
// The state is JSON:
//   {v: 1, screen: 'menu' | 'game' | 'review', saves: the Saved Games list is open,
//    side, level, clock, flip, sound: the menu's settings,
//    game:   {pgn: the game as a save's PGN text (moves, AI or two players, level, side, clocks),
//             redo: undone moves, clockAt: the clocks after earlier moves (for undo),
//             over: [headline, detail, result] once the game has ended, saveFile},
//    review: {moves, at: moves shown, result}}

const LIVE_KEY = 'chess-live', RESUME_PREFIX = 'resume:', RESUME_MS = 60000;

Object.assign(App.prototype, {

  // Everything needed to carry on where the game is now
  snapshot() {
    const screen = this.m ? 'menu' : this.reviewing ? 'review' : 'game';
    const state = { v: 1, screen, saves: this.browsing, side: this.side, level: this.aiLevel,
                    clock: this.clockSetting, flip: this.flip, sound: this.sounds.enabled };
    if (screen === 'review') {
      state.review = { moves: this.reviewMoves, at: this.reviewIndex, result: this.reviewResultText,
                       save: { savedAs: this.reviewSaveFile, details: this.reviewSaveDetails, fromSaves: this.reviewFromSaves } };
    } else if (screen === 'game') {
      const clockAt = {};
      for (const [moves, t] of Object.entries(this.clockAt)) if (t.true !== null) clockAt[moves] = [t.true, t.false];
      state.game = {
        pgn: ChessModel.saves.pgn(this.new, ...this.saveDetails()),
        redo: this.new.redoStack.map((m) => [m.start, m.end, m.promotion]),
        clockAt,
        over: this.gameEnded && this.gameOverText ? [...this.gameOverText, this.forcedResult] : null,
        saveFile: this.saveFile,
      };
    }
    return state;
  },

  // Put the game where snapshot() found it. Throws if the state can't be used.
  restore(state) {
    if (state.v !== 1 || !['menu', 'game', 'review'].includes(state.screen)) throw new Error('not a state this version understands');
    this.side = !!state.side;
    this.flip = !!state.flip;
    this.sounds.enabled = !!state.sound;
    this.setLevel(Number(state.level) || DEFAULT_LEVEL);
    this.clockSetting = ((Number(state.clock) || 0) % CLOCK_CHOICES.length + CLOCK_CHOICES.length) % CLOCK_CHOICES.length;
    if (state.screen === 'review') {
      this.startReview(state.review.moves.map((move) => [move[0], move[1], move[2]]), state.review.result, state.review.save || {});
      this.reviewStep(Number(state.review.at) || 0);
    } else if (state.screen === 'game') {
      const saved = state.game;
      const loaded = Game.fromPGN(saved.pgn);
      loaded.redoStack = saved.redo.map(([start, end, promotion]) => ({ start, end, promotion }));
      this.resumeGame(loaded, new ChessModel.SaveInfo(null, saved.pgn));
      for (const [moves, [white, black]] of Object.entries(saved.clockAt || {})) {
        this.clockAt[moves] = { true: white, false: black };
      }
      if (saved.over) {
        // As it was, without the sound of the game ending again
        this.gameEnded = true;
        this.gameOverText = [saved.over[0], saved.over[1]];
        this.forcedResult = saved.over[2];
      }
      this.saveFile = saved.saveFile && ChessModel.saves.exists(saved.saveFile) ? saved.saveFile : null;
    }
    this.m = state.screen === 'menu';
    if (state.saves) this.openSaves();
  },

  // Keep the current state in localStorage. Called every frame; it only
  // writes when something has changed (running clocks count once a second).
  autosave() {
    const log = this.new.moveLog, redo = this.new.redoStack;
    const changes = [this.m, this.browsing, this.reviewing, this.side, this.aiLevel, this.clockSetting, this.flip,
      this.sounds.enabled, this.aiOn, log.length, log.length ? log[log.length - 1].san : '', redo.length,
      this.timeLeft.true === null ? '' : fl(this.timeLeft.true), this.timeLeft.false === null ? '' : fl(this.timeLeft.false),
      this.gameEnded, this.gameOverText, this.forcedResult, this.saveFile, this.reviewResultText].join('|');
    if (changes === this.liveSaved) return;
    this.liveSaved = changes;
    try {
      localStorage.setItem(LIVE_KEY, JSON.stringify(this.snapshot()));
    } catch (error) { /* storage full or switched off: the game itself goes on */ }
  },

  // At startup: if the site has just asked for the game to carry on in this
  // tab, restore it and return true. Otherwise, or if that fails, the game is
  // left at a normal start (the menu).
  resumeFromSite() {
    let text;
    try {
      const key = RESUME_PREFIX + window.location.pathname;
      const age = Date.now() - Number(localStorage.getItem(key) === null ? NaN : localStorage.getItem(key));
      if (!(age >= 0 && age < RESUME_MS)) return false;
      localStorage.removeItem(key);
      text = localStorage.getItem(LIVE_KEY);
    } catch (error) {
      return false;
    }
    try {
      this.restore(JSON.parse(text));
      return true;
    } catch (error) {
      this.newGame();   // whatever was half restored is dropped
      this.goToMenu();
      return false;
    }
  },
});

// How many moves of the reviewed game are on the board
Object.defineProperty(App.prototype, 'reviewIndex', { get() { return this.new.moveLog.length; } });

// ══ Start ═════════════════════════════════════════════════════════════════

(function () {
  const message = (text) => { document.getElementById('message').textContent = text; };
  if (typeof createChessEngine !== 'function' || typeof chessEngineApi !== 'function') {
    message('The chess engine is missing from this page.');
    return;
  }
  const canvas = document.getElementById('canvas');
  canvas.width = Math.max(160, window.innerWidth);
  canvas.height = Math.max(180, window.innerHeight);
  canvas.style.width = `${canvas.width}px`;
  canvas.style.height = `${canvas.height}px`;
  Promise.all([createChessEngine(), ChessDraw.loadFont(CONFIG.font || 'ka1.ttf'),
               ChessDraw.loadImage(CONFIG.sprites || 'spritesheet.png')])
    .then(([module, , sheet]) => {
      const api = chessEngineApi(module);
      ChessModel.init(api);
      const engine = new ChessDraw.Engine(api, CONFIG.worker || 'chess_engine_worker.js');
      const app = new App(canvas, api, engine, sheet, new Sounds(CONFIG.sounds || 'sounds'));
      message('');
      window.chessApp = app;   // for tests, and for the curious
      app.resumeFromSite();    // carry on from another tab, if the site asked for that
      app.start();
    })
    .catch((error) => message('Chess could not start: ' + error));
})();
