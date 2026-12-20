// The web version of Chess: the whole game drawn on one HTML5 canvas.
//
// It is the JavaScript twin of the desktop game (play.py): the same layout,
// colours, font, sounds and controls, so the two look and work alike. The
// title screen, Saved Games and Game Review are in screens.js; this file has
// the board, the computer opponent, the clock, the status bar and the main
// loop. Rules and AI are the C++ engine, compiled to WebAssembly.
'use strict';

const { fl, makeCanvas, Painter, PixelFont, scaledTile, Sounds, soundForMove } = ChessDraw;
const { Game } = ChessModel;

const CONFIG = window.CHESS_CONFIG || {};
const LEVELS = CONFIG.levels || { 3: { name: 'Improver', elo: 1400, tier: 2, limits: { max_nodes: 1500, tie_margin: 10 } } };
const MIN_LEVEL = 1, MAX_LEVEL = Math.max(...Object.keys(LEVELS).map(Number));
const DEFAULT_LEVEL = CONFIG.defaultLevel || 3;
const LEVEL_FOR_DEPTH = CONFIG.levelForDepth || { 1: 2, 2: 4, 3: 6 };
// The clocks the menu offers, in the order a click steps through them:
// [seconds per side, seconds added to your clock after each of your moves]; null = no clock
const CLOCK_CHOICES = [null, [5 * 60, 0], [10 * 60, 0], [3 * 60, 2], [5 * 60, 3], [10 * 60, 5]];
// 'Clock: off', 'Clock: 5 min', 'Clock: 5 min +3' (3 seconds a move)
const clockLabel = (choice) => (!choice ? 'Clock: off'
  : `Clock: ${Math.floor(choice[0] / 60)} min` + (choice[1] ? ` +${choice[1]}` : ''));

const WHITE = [230, 196, 146], BLACK = [84, 54, 36];
const BAR_COLOUR = [52, 34, 22], BAR_TEXT = [240, 225, 200], BAR_DIM = [150, 125, 100];
const PROMO_CHOICES = ['Q', 'N', 'R', 'B'];
const AI_MIN_MS = 350;   // the AI's move is shown no sooner than this after yours
const SPRITE_COLUMN = { P: 0, R: 1, N: 2, B: 3, Q: 4, K: 5 };

const levelElo = (level) => LEVELS[Math.max(MIN_LEVEL, Math.min(MAX_LEVEL, level))].elo;
const levelLimits = (level) => Object.assign({}, LEVELS[Math.max(MIN_LEVEL, Math.min(MAX_LEVEL, level))].limits);
const randomSeed = () => Math.floor(Math.random() * 4294967296);

// The site (henrywu.app) can show the game in a frame, beside its commentary
// on how you're playing: tellSite() tells it what happens on the board.
const GAME_ID = 'chess';

// Tells the page around the game (the site's game player), if any, what happens: for its commentary.
function tellSite(event, detail) {
  if (window.parent === window) return;            // (played in a tab of its own: no one to tell)
  try { window.parent.postMessage({ type: 'game-event', game: GAME_ID, event: event, detail: detail || {} }, location.origin); } catch (e) {}
}

function formatTime(seconds) {
  seconds = Math.max(0, fl(seconds + 0.999));   // round up: show 0:00 only when it's really out
  return `${fl(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

class Rect {
  constructor(x, y, w, h) { this.x = x; this.y = y; this.w = w; this.h = h; }
  get right() { return this.x + this.w; }
  get bottom() { return this.y + this.h; }
  get centre() { return [this.x + fl(this.w / 2), this.y + fl(this.h / 2)]; }
  contains(px, py) { return px >= this.x && px < this.x + this.w && py >= this.y && py < this.y + this.h; }
  collides(other) {
    return this.x < other.x + other.w && other.x < this.x + this.w
      && this.y < other.y + other.h && other.y < this.y + this.h;
  }
  inflated(dx, dy) { return new Rect(this.x - fl(dx / 2), this.y - fl(dy / 2), this.w + dx, this.h + dy); }
}

class App {
  constructor(canvas, api, engine, sheet, sounds) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.paint = new Painter(this.ctx);
    this.api = api;
    this.engine = engine;
    this.sheet = sheet;           // the sprite sheet image
    this.sounds = sounds;         // M or the menu switch turns them off
    this.soundAt = null;          // [game, moves played] the last time a sound was considered

    this.new = new Game();
    this.flip = false;
    this.opening = '';
    this.openingAt = null;
    this.m = true;                // true while the menu is showing
    this.side = true;             // the colour you play (shown at the bottom)
    // The computer opponent: on or off, and its level on the dial (1-10)
    this.aiLevel = DEFAULT_LEVEL;
    this.aiOn = false;

    // Game state
    this.clockSetting = 0;                          // index into CLOCK_CHOICES
    this.timeLeft = { true: null, false: null };    // seconds left for White / Black
    this.clockAt = {};       // moves played -> clocks at that moment, for undo/redo
    this.lastMoves = 0;
    this.gameEnded = false;
    this.gameOverText = null;   // [headline, detail]
    this.forcedResult = null;   // PGN result when the game ended without mate (resign, time...)
    this.checkedAt = null;      // position last checked for game over
    this.toastText = null;
    this.toastUntil = 0;
    this.confirmResignUntil = 0;

    // Selection state
    this.isSelected = false;
    this.selectedSquare = '';
    this.tempresult = [];
    this.tempattack = [];
    this.promoPending = null;   // [start, end] while the promotion picker is open
    // Drag to move: the piece the pointer is being held down on, where the
    // press was, and whether the piece has been lifted off its square yet
    this.dragFrom = '';
    this.dragStart = [0, 0];
    this.dragging = false;
    this.mouse = { x: -1, y: -1, down: false };
    this.mbhold = false;        // mouse button held last frame
    this.click = false;         // a new click this frame, not yet used
    this.events = [];           // key presses and wheel turns waiting for the next frame

    // The AI's searches: each is tagged with a token; undo/redo/new game bump
    // the token so an answer for an old position is ignored
    this.aiToken = 0;
    this.aiStartedToken = null;
    this.aiStartedAt = 0;
    this.aiResults = new Map();
    this.caption = null;

    // Game review
    this.reviewing = false;
    this.reviewMoves = [];
    this.reviewResults = [];
    this.reviewToken = 0;
    this.reviewResultText = '';
    this.reviewPlaying = false;
    this.reviewTimer = 0;

    // Saved games
    this.saveFile = null;
    this.browsing = false;
    this.saves = [];
    this.saveSel = 0;
    this.saveScroll = 0;
    this.confirmDelete = [null, 0];   // [path, until ms] armed by a first Delete press
    this.saveButtons = {};
    this.saveRows = {};
    this.menuButtons = {};
    this.dialMarks = {};
    // Menu background: a demo game the AI plays against itself
    this.demo = new Game();
    this.demoTimer = 0;
    this.saveButtonsTop = 0;

    this.pieceCache = new Map();
    this.layout(canvas.width, canvas.height);
  }

  now() { return performance.now(); }

  // ── Layout ────────────────────────────────────────────────────────────

  static barHeight(w, h) { return Math.max(28, fl(Math.min(w, h) / 16)); }

  // Piece pictures at a size, scaled without smoothing: {letter: canvas}
  pieces(size) {
    let set = this.pieceCache.get(size);
    if (!set) {
      set = {};
      for (const [letter, column] of Object.entries(SPRITE_COLUMN)) {
        set[letter] = scaledTile(this.sheet, column, 0, size);
        set[letter.toLowerCase()] = scaledTile(this.sheet, column, 1, size);
      }
      if (this.pieceCache.size > 8) this.pieceCache.clear();
      this.pieceCache.set(size, set);
    }
    return set;
  }

  // Fit the board and status bar to a canvas of w x h pixels
  layout(w, h) {
    this.width = w;
    this.height = h;
    this.bar = App.barHeight(w, h);
    this.size = fl(Math.max(160, Math.min(w, h - this.bar)) / 8) * 8;
    this.square = this.size / 8;
    this.pieceSize = fl(this.square * 4 / 5);
    this.cent = fl((this.square - this.pieceSize) / 2);
    this.ox = Math.max(0, fl((w - this.size) / 2));   // board's left edge (centred)
    this.oy = 0;
    this.pieceImages = this.pieces(this.pieceSize);
    this.text = new PixelFont(Math.max(12, fl(this.square / 2)));
    this.small = new PixelFont(Math.max(10, fl(this.bar * 9 / 20)));
    this.medium = new PixelFont(Math.max(12, fl(this.square * 3 / 10)));
    this.badgeFont = new PixelFont(Math.max(8, fl(this.square * 11 / 50)));
    this.titleFont = new PixelFont(Math.max(24, this.square));
    this.makeMenuBackground(w, h);
    this.makeCheckGlow();
    this.layer = makeCanvas(w, h);   // scratch picture for see-through shapes
  }

  // Check: red glow behind the king, strongest in the middle
  makeCheckGlow() {
    const sq = this.square;
    this.checkGlow = makeCanvas(sq, sq);
    const ctx = this.checkGlow.getContext('2d');
    const pixels = ctx.createImageData(sq, sq);
    const steps = Math.max(8, fl(sq / 3));
    const centre = fl(sq / 2);
    for (let y = 0; y < sq; y++) {
      for (let x = 0; x < sq; x++) {
        const distance = Math.hypot(x - centre, y - centre);
        // rings from the outside in: each smaller ring a bit redder and more solid
        let ring = -1;
        for (let i = 0; i < steps; i++) {
          if (distance <= fl(sq * 0.62 * (1 - i / steps)) + 1) ring = i;
          else break;
        }
        if (ring < 0) continue;
        const t = ring / steps, at = (y * sq + x) * 4;
        pixels.data[at] = 255 - fl(60 * (1 - t));
        pixels.data[at + 3] = fl(230 * t);
      }
    }
    ctx.putImageData(pixels, 0, 0);
  }

  // Keep the game exactly as big as the part of the page you can see. On a
  // phone that changes as the browser's address bar slides in and out, and it
  // is not what CSS calls 100vh - sizing by that left the game stretched, off
  // centre and cut off at the bottom.
  fitBrowser() {
    const view = window.visualViewport;
    const w = Math.round(view ? view.width : window.innerWidth);
    const h = Math.round(view ? view.height : window.innerHeight);
    if (w < 160 || h < 180) return;   // the page is hidden or not laid out yet
    const style = this.canvas.style;
    if (style.width !== `${w}px` || style.height !== `${h}px`) {
      style.width = `${w}px`;
      style.height = `${h}px`;
    }
    if (w !== this.canvas.width || h !== this.canvas.height) {
      this.canvas.width = w;
      this.canvas.height = h;
      this.layout(w, h);
    }
  }

  // Top-left pixel of a board cell, counted on screen (row 0 = top)
  cell(col, row) { return [this.ox + col * this.square, this.oy + row * this.square]; }

  // [col, row] of the board cell under the mouse, or null if off the board
  mouseCell() {
    const col = fl((this.mouse.x - this.ox) / this.square), row = fl((this.mouse.y - this.oy) / this.square);
    return col >= 0 && col < 8 && row >= 0 && row < 8 ? [col, row] : null;
  }

  // Which colour is at the bottom of the board. With Flip board on, in a
  // two-player game, it's whoever is to move (not during a review).
  viewSide(side) {
    if (this.flip && this.aiDepth === 0 && !this.reviewing) return this.whiteTurn;
    return side;
  }

  // Top-left pixel of a chess square for drawing
  squarePixel(square, vs) {
    let c = square.charCodeAt(0) - 97, r = 56 - square.charCodeAt(1);
    if (!vs) { r = 7 - r; c = 7 - c; }
    return this.cell(c, r);
  }

  // The chess square under the mouse, or null if off the board
  clickedSquare(vs) {
    const found = this.mouseCell();
    if (!found) return null;
    let [col, row] = found;
    if (!vs) { col = 7 - col; row = 7 - row; }
    return 'abcdefgh'[col] + (8 - row);
  }

  // ── AI ────────────────────────────────────────────────────────────────

  // 0 when there is no computer opponent; otherwise 1, 2 or 3 for an Easy,
  // Medium or Hard level (the dial's exact level is aiLevel)
  get aiDepth() { return this.aiOn ? LEVELS[this.aiLevel].tier : 0; }
  set aiDepth(depth) {
    this.aiOn = depth > 0;
    if (depth > 0 && LEVELS[this.aiLevel].tier !== depth) this.aiLevel = LEVEL_FOR_DEPTH[depth] || DEFAULT_LEVEL;
  }

  setLevel(level) { this.aiLevel = Math.max(MIN_LEVEL, Math.min(MAX_LEVEL, fl(level))); }
  get whiteTurn() { return this.new.whiteTurn; }
  aiThinking() { return this.aiStartedToken === this.aiToken && !this.aiResults.has(this.aiToken); }

  // A quick search on the page itself, for the menu's demo game and draw
  // offers: {start, end, promotion, score}, start null when there is no move
  searchNow(game, limits) {
    const found = this.api.search(game.g, limits);
    return { start: found.from >= 0 ? ChessModel.squareName(found.from) : null,
             end: found.to >= 0 ? ChessModel.squareName(found.to) : null,
             promotion: (found.promotion || 'q').toUpperCase(), score: found.score };
  }

  // Start the AI on its turn, and play its move once the search is done.
  // The search runs in the engine's Web Worker; frames (and the AI's clock)
  // keep running meanwhile.
  updateAI(side) {
    if (this.aiDepth === 0 || this.whiteTurn === side) return;
    if (this.aiResults.has(this.aiToken)) {
      // the lower levels answer in milliseconds: don't move before the eye can follow
      if (this.now() - this.aiStartedAt < AI_MIN_MS) return;
      const move = this.aiResults.get(this.aiToken);
      this.aiResults.clear();   // drop stale results from cancelled searches
      if (move) this.new.move(move.start, move.end, move.promotion);
      this.aiToken++;
    } else if (this.aiStartedToken !== this.aiToken) {
      const token = this.aiStartedToken = this.aiToken;
      this.aiStartedAt = this.now();
      const limits = Object.assign({ seed: randomSeed() }, levelLimits(this.aiLevel));
      this.engine.search(this.new.engineMoves(), this.new.fen(), limits).then((answer) => {
        this.aiResults.set(token, answer.ok && answer.from >= 0
          ? { start: ChessModel.squareName(answer.from), end: ChessModel.squareName(answer.to),
              promotion: (answer.promotion || 'q').toUpperCase() }
          : null);
      });
    }
  }

  cancelAI() { this.aiToken++; }
  isAITurn(side) { return this.aiDepth > 0 && this.whiteTurn !== side; }

  // ── Game actions ──────────────────────────────────────────────────────

  setGame(game) {
    if (this.new && this.new !== game) this.new.free();
    this.new = game;
  }

  newGame() {
    this.stopReview();
    this.saveFile = null;   // a new game saves to a new file
    this.setGame(new Game());
    this.cancelAI();
    this.clearSelection();
    this.gameEnded = false; this.gameOverText = null; this.forcedResult = null; this.checkedAt = null;
    const limit = this.clockLimit();
    this.timeLeft = { true: limit, false: limit };
    this.clockAt = { 0: Object.assign({}, this.timeLeft) };
    this.lastMoves = 0;
  }

  endGame(headline, detail, result = null) {
    this.gameEnded = true;
    this.gameOverText = [headline, detail];
    this.forcedResult = result;
    this.clearSelection();
    this.cancelAI();
    this.sounds.play('end');
  }

  // Undo one move, or in AI mode back to the player's turn
  undo(side) {
    if (!this.new.back()) return false;
    if (this.isAITurn(side)) this.new.back();
    this.resume();
    return true;
  }

  // Redo one move, or in AI mode the player's move plus the AI's reply
  redo(side) {
    if (!this.new.forward()) return false;
    if (this.isAITurn(side)) this.new.forward();
    this.resume();
    return true;
  }

  // After undo/redo the game continues, even if it had ended, with the clocks
  // as they were at that point in the game
  resume() {
    this.lastMoves = this.new.moveLog.length;
    const saved = this.clockAt[this.lastMoves];
    if (saved) {
      this.timeLeft = Object.assign({}, saved);
    } else if (this.timeLeft.true !== null) {
      // Before the point a saved game was loaded: times unknown, so start fresh
      const limit = this.clockLimit();
      this.timeLeft = { true: limit, false: limit };
    }
    this.cancelAI();
    this.clearSelection();
    this.gameEnded = false; this.gameOverText = null; this.forcedResult = null; this.checkedAt = null;
  }

  toast(text, ms = 2500) {
    this.toastText = text;
    this.toastUntil = this.now() + ms;
  }

  resign() {
    if (this.gameEnded) return;
    const now = this.now();
    if (now > this.confirmResignUntil) {   // ask first, so a stray click can't lose the game
      this.confirmResignUntil = now + 3000;
      this.toast('Resign? Press again to confirm', 3000);
      return;
    }
    this.confirmResignUntil = 0;
    this.toastText = null;
    const loser = this.aiDepth > 0 ? this.side : this.whiteTurn;
    this.endGame(`${loser ? 'Black' : 'White'} wins`, `${loser ? 'White' : 'Black'} resigned`, loser ? '0-1' : '1-0');
  }

  // Whether the AI accepts a draw offer: yes if it's clearly worse, or if it is
  // about level and the game has gone on a while (20+ moves each)
  acceptsDraw(aiIsWhite) {
    const score = this.searchNow(this.new, { max_depth: 2 }).score;
    const mine = aiIsWhite ? score : -score;
    return mine <= -50 || (mine <= 50 && this.new.moveLog.length >= 40);
  }

  offerDraw() {
    if (this.gameEnded) return;
    if (this.aiDepth === 0 || this.acceptsDraw(!this.side)) this.endGame('Draw', 'by agreement', '1/2-1/2');
    else this.toast('The AI declines the draw');
  }

  // Seconds each side starts with on the chosen clock; null = no clock
  clockLimit() {
    const choice = CLOCK_CHOICES[this.clockSetting];
    return choice ? choice[0] : null;
  }

  // Seconds added to a player's clock after each move they make
  clockIncrement() {
    const choice = CLOCK_CHOICES[this.clockSetting];
    return choice ? choice[1] : 0;
  }

  tickClock(dtMs) {
    const moves = this.new.moveLog.length;
    if (moves > this.lastMoves) {   // a move was just played
      const increment = this.clockIncrement();
      if (increment && this.timeLeft.true !== null && !this.gameEnded) {
        for (let ply = this.lastMoves + 1; ply <= moves; ply++) this.timeLeft[ply % 2 === 1] += increment;   // odd half-moves are White's
      }
      this.clockAt[moves] = Object.assign({}, this.timeLeft);   // remember both clocks, for undo
    }
    this.lastMoves = moves;
    const turn = this.whiteTurn;
    if (this.gameEnded || this.timeLeft[turn] === null) return;
    this.timeLeft[turn] -= dtMs / 1000;
    if (this.timeLeft[turn] <= 0) {
      this.timeLeft[turn] = 0;
      const [loser, winner] = turn ? ['White', 'Black'] : ['Black', 'White'];
      if (this.new.canMate(!turn)) this.endGame(`${winner} wins`, `${loser} ran out of time`, turn ? '0-1' : '1-0');
      else this.endGame('Draw', `${loser} out of time, no mating material`, '1/2-1/2');
    }
  }

  // Look for mate/draw, only when the position changed
  checkGameOver() {
    const moves = this.new.moveLog.length;
    if (this.gameEnded || (this.checkedAt && this.checkedAt[0] === this.new && this.checkedAt[1] === moves)) return;
    this.checkedAt = [this.new, moves];
    const result = this.new.result();
    if (result === '1-0' || result === '0-1') this.endGame(result === '1-0' ? 'White wins' : 'Black wins', 'by checkmate');
    else if (result === '1/2-1/2') this.endGame('Draw', this.new.drawReason());
  }

  // ── Board and selection ───────────────────────────────────────────────

  clearSelection() {
    this.dropDrag();
    this.promoPending = null;
    this.isSelected = false;
    this.selectedSquare = '';
    this.tempresult = [];
    this.tempattack = [];
  }

  isCurrentPlayerPiece(square) {
    const colour = this.new.colour(square);
    return (this.whiteTurn && colour === 1) || (!this.whiteTurn && colour === 2);
  }

  // Screen cells of the promotion picker: a column of 4 squares starting at
  // the promotion square and running toward the middle of the board
  promoCells(vs) {
    const [start, end] = this.promoPending;
    const c = end.charCodeAt(0) - 97, r = 56 - end.charCodeAt(1);
    const [col, row] = vs ? [c, r] : [7 - c, 7 - r];
    const step = row < 4 ? 1 : -1;
    const white = this.new.colour(start) === 1;
    return PROMO_CHOICES.map((p, i) => [col, row + i * step, white ? p : p.toLowerCase()]);
  }

  // Draw the picker; on a click, promote to the chosen piece or cancel
  promotionPicker(vs) {
    const cells = this.promoCells(vs);
    this.paint.rect([0, 0, 0, 120], this.ox, this.oy, this.size, this.size);
    const under = this.mouseCell();
    const isUnder = (col, row) => under !== null && under[0] === col && under[1] === row;
    for (const [col, row, piece] of cells) {
      const [x, y] = this.cell(col, row);
      this.paint.rect(isUnder(col, row) ? [255, 255, 255] : [225, 225, 225], x, y, this.square, this.square,
        fl(this.square / 6));
      this.paint.blit(this.pieceImages[piece], x + this.cent, y + this.cent);
    }
    if (this.click) {
      this.click = false;
      const [start, end] = this.promoPending;
      for (const [col, row, piece] of cells) {
        if (isUnder(col, row)) {
          this.new.move(start, end, piece.toUpperCase());
          break;
        }
      }
      this.clearSelection();   // chose a piece, or clicked away to cancel
    }
  }

  select(side) {
    const vs = this.viewSide(side);
    if (this.promoPending) {
      this.promotionPicker(vs);
      return;
    }
    if (this.isSelected && !this.isCurrentPlayerPiece(this.selectedSquare)) this.clearSelection();

    const sq = this.click ? this.clickedSquare(vs) : null;
    if (sq === null) {   // clicks off the board are left for the status bar
      if (this.dragFrom) this.updateDrag(vs);
      return;
    }
    this.click = false;
    this.dropDrag();
    // Try to move the selected piece to the clicked square
    if (this.tryMove(sq)) return;
    // Select a new piece or clear
    if (this.isCurrentPlayerPiece(sq)) {
      [this.tempresult, this.tempattack] = this.new.legalFiltered(sq);
      this.isSelected = true;
      this.selectedSquare = sq;
      // Keeping the button (or finger) down and moving it drags the piece
      this.dragFrom = sq;
      this.dragStart = [this.mouse.x, this.mouse.y];
    } else {
      this.clearSelection();
    }
  }

  // Move the selected piece to sq if that is one of its legal moves (a pawn
  // reaching the last rank opens the promotion picker instead). Clicks and
  // drags both play their moves through here. False if nothing happened.
  tryMove(sq) {
    if (!(this.isSelected && (this.tempresult.includes(sq) || this.tempattack.includes(sq)))) return false;
    if (this.new.isPromotion(this.selectedSquare, sq)) {
      // Pawn reached the last rank: let the player pick the piece
      const start = this.selectedSquare;
      this.clearSelection();
      this.promoPending = [start, sq];
      return true;
    }
    if (this.new.move(this.selectedSquare, sq)) {
      this.clearSelection();
      return true;
    }
    return false;
  }

  // ── Drag to move ──────────────────────────────────────────────────────

  // Follow a press that began on one of your pieces. While the button (or
  // finger) is held, moving more than a few pixels lifts the piece. Letting go
  // on a square it can move to plays the move; anywhere else the piece goes
  // back to its square and stays selected, as if it had been clicked.
  updateDrag(vs) {
    if (this.mbhold) {
      if (!this.dragging) {
        const reach = Math.max(4, fl(this.square / 8));
        this.dragging = Math.abs(this.mouse.x - this.dragStart[0]) > reach
          || Math.abs(this.mouse.y - this.dragStart[1]) > reach;
      }
      return;
    }
    const target = this.dragging ? this.clickedSquare(vs) : null;
    this.dropDrag();
    if (target !== null) this.tryMove(target);
  }

  // Stop dragging without playing a move: the piece is back on its square
  dropDrag() {
    this.dragFrom = '';
    this.dragging = false;
  }

  // The piece being dragged, centred on the pointer, on top of everything
  drawDragged() {
    if (!this.dragging) return;
    const image = this.pieceImages[this.new.name(this.dragFrom)];
    if (image) this.paint.blit(image, this.mouse.x - fl(this.pieceSize / 2), this.mouse.y - fl(this.pieceSize / 2));
  }

  tint(colour, square, vs) {
    const [x, y] = this.squarePixel(square, vs);
    this.paint.rect(colour, x, y, this.square, this.square);
  }

  drawBase() {
    this.paint.rect(BAR_COLOUR, 0, 0, this.width, this.height);   // around the board when the window is wide
    for (let col = 0; col < 8; col++) {
      for (let row = 0; row < 8; row++) {
        const [x, y] = this.cell(col, row);
        this.paint.rect((col + row) % 2 ? BLACK : WHITE, x, y, this.square, this.square);
      }
    }
  }

  drawBoard(side) {
    this.drawBase();
    const vs = this.viewSide(side);
    const log = this.new.moveLog;
    if (log.length) {   // tint the from/to squares of the last move
      const last = log[log.length - 1];
      for (const sq of [last.start, last.end]) this.tint([255, 255, 51, 105], sq, vs);
    }
    if (this.isSelected) {   // selected piece yellow, moves green, captures red
      this.tint([255, 255, 51, 105], this.selectedSquare, vs);
      for (const target of this.tempresult) this.tint([90, 190, 60, 130], target, vs);
      for (const target of this.tempattack) this.tint([225, 60, 45, 140], target, vs);
    }
    for (const white of [true, false]) {   // under the pieces, so the king sits on the glow
      if (this.new.inCheck(white)) {
        const king = this.new.locateKing(white);
        if (king) this.paint.blit(this.checkGlow, ...this.squarePixel(king, vs));
      }
    }
    const cells = this.new.cells;
    // a piece being dragged is drawn at the pointer instead (drawDragged): its square shows empty
    const lifted = this.dragging ? (56 - this.dragFrom.charCodeAt(1)) * 8 + this.dragFrom.charCodeAt(0) - 97 : -1;
    for (let i = 0; i < 64; i++) {
      const piece = cells[i];
      if (piece === ' ' || i === lifted) continue;
      const [r, c] = vs ? [i >> 3, i % 8] : [7 - (i >> 3), 7 - (i % 8)];
      const [x, y] = this.cell(c, r);
      this.paint.blit(this.pieceImages[piece], x + this.cent, y + this.cent);
    }
  }

  drawGameOver() {
    if (this.gameOverText === null) return;
    const sq = this.square;
    this.paint.rect([0, 0, 0, 120], this.ox, this.oy, this.size, this.size);
    const [headline, detail] = this.gameOverText;
    const big = this.text.render(headline, [255, 255, 255]);
    const cx = this.ox + this.size / 2, cy = this.oy + this.size / 2;
    // Dark panel behind the text and buttons so they read clearly over pieces
    const panelW = Math.min(this.size - fl(sq / 2), Math.max(big.width, sq * 5) + sq);
    const top = cy - big.height - fl(sq / 3);
    const bottom = cy + 4 + this.small.getHeight() * 2 + this.medium.getHeight() + sq;
    this.paint.rect([25, 16, 10, 215], cx - fl(panelW / 2), top, panelW, bottom - top, fl(sq / 5));
    this.paint.blit(big, cx - fl(big.width / 2), cy - big.height);
    let y = cy + 4;
    if (detail) {
      const sub = this.small.render(detail, [235, 220, 200]);
      this.paint.blit(sub, cx - fl(sub.width / 2), y);
      y += sub.height;
    }

    // Buttons: review the game, or back to the menu
    const buttons = [['Review', () => this.reviewCurrent()], ['Menu', () => this.goToMenu()]];
    const padX = fl(sq / 4), padY = fl(sq / 8), gap = fl(sq / 4);
    const labels = buttons.map(([label]) => this.medium.render(label, [240, 225, 200]));
    const widths = labels.map((s) => s.width + padX * 2);
    const h = labels[0].height + padY * 2;
    let x = cx - fl((widths.reduce((a, b) => a + b, 0) + gap * (buttons.length - 1)) / 2);
    y += fl(sq / 3);
    this.gameOverButtons = {};
    buttons.forEach(([label, action], i) => {
      const rect = new Rect(x, y, widths[i], h);
      this.gameOverButtons[label] = rect;
      const hover = rect.contains(this.mouse.x, this.mouse.y);
      this.paint.rect(hover ? [110, 78, 52] : [72, 48, 32], rect.x, rect.y, rect.w, rect.h, 6);
      this.paint.outline([150, 110, 75], rect.x, rect.y, rect.w, rect.h, 2, 6);
      this.paint.blit(labels[i], x + padX, y + padY);
      if (hover && this.click) {
        this.click = false;
        action();
      }
      x += widths[i] + gap;
    });
    const hint = this.small.render('or press left arrow to undo', [190, 170, 145]);
    this.paint.blit(hint, cx - fl(hint.width / 2), y + h + fl(sq / 6));
  }

  goToMenu() {
    this.m = true;
    this.browsing = false;
    this.cancelAI();
    this.stopReview();
  }

  // ── Status bar ────────────────────────────────────────────────────────

  // Clocks / turn on the left, buttons on the right
  statusBar() {
    const y = this.oy + this.size;
    this.paint.rect(BAR_COLOUR, 0, y, this.width, this.bar);
    const pad = fl(this.bar / 3);

    // Buttons, laid out from the right edge
    const buttons = [['Load', () => this.load(), false], ['Save', () => this.save(), false],
                     ['Draw', () => this.offerDraw(), true], ['Resign', () => this.resign(), true]];
    let x = this.width - pad;
    this.barButtons = {};
    for (const [label, action, needsGame] of buttons) {
      const disabled = this.gameEnded && needsGame;
      const w = this.small.size(label)[0] + pad;
      const rect = new Rect(x - w, y + 4, w, this.bar - 8);
      this.barButtons[label] = rect;
      const hover = rect.contains(this.mouse.x, this.mouse.y) && !disabled;
      this.paint.rect(hover ? [95, 66, 45] : [72, 48, 32], rect.x, rect.y, rect.w, rect.h, 4);
      const surf = this.small.render(label, disabled ? BAR_DIM : BAR_TEXT);
      this.paint.blit(surf, rect.x + fl(pad / 2), y + fl((this.bar - surf.height) / 2));
      if (hover && this.click) {
        this.click = false;
        action();
      }
      x -= w + fl(pad / 2);
    }
    const buttonsLeft = x;

    // Left side: clocks if on, otherwise whose turn it is
    let parts;
    if (this.timeLeft.true !== null) {
      parts = [[`W ${formatTime(this.timeLeft.true)}`, this.whiteTurn],
               [`B ${formatTime(this.timeLeft.false)}`, !this.whiteTurn]];
    } else if (this.gameEnded) {
      parts = [[this.gameOverText ? this.gameOverText[0] : 'Game over', true]];
    } else if (this.aiThinking()) {
      parts = [['AI thinking...', true]];
    } else {
      parts = [[this.whiteTurn ? 'White to move' : 'Black to move', true]];
    }
    x = pad;
    for (const [text, active] of parts) {
      const surf = this.renderText(text, active && !this.gameEnded ? [255, 255, 255] : BAR_DIM);
      if (x + surf.width > buttonsLeft) break;   // too narrow: skip rather than overlap
      this.paint.blit(surf, x, y + fl((this.bar - surf.height) / 2));
      x += surf.width + pad * 2;
    }
  }

  // Status-bar text. The pixel font has no ':' glyph, so colons (in clock
  // times) are drawn as two small square dots instead.
  renderText(text, colour) {
    if (!text.includes(':')) return this.small.render(text, colour);
    const key = `${this.small.native}|${this.small.scale}|${colour.join(',')}|${text}`;
    this.colonCache = this.colonCache || new Map();
    let surf = this.colonCache.get(key);
    if (surf) return surf;
    const parts = text.split(':').map((t) => this.small.render(t, colour));
    const h = Math.max(...parts.map((s) => s.height));
    const dot = Math.max(2, fl(h / 8)), gapW = dot * 3;
    surf = makeCanvas(parts.reduce((sum, s) => sum + s.width, 0) + gapW * (parts.length - 1), h);
    const ctx = surf.getContext('2d');
    ctx.fillStyle = ChessDraw.css(colour);
    let x = 0;
    parts.forEach((s, i) => {
      ctx.drawImage(s, x, 0);
      x += s.width;
      if (i < parts.length - 1) {
        for (const dy of [fl(h * 3 / 10), fl(h * 6 / 10)]) ctx.fillRect(x + dot, dy, dot, dot);
        x += gapW;
      }
    });
    if (this.colonCache.size > 600) this.colonCache.clear();
    this.colonCache.set(key, surf);
    return surf;
  }

  // Short message near the bottom of the board (or at height y)
  drawToast(y = null) {
    if (!this.toastText || this.now() > this.toastUntil) return;
    const surf = this.small.render(this.toastText, [255, 255, 255]);
    const w = surf.width + 24, h = surf.height + 14;
    const x = this.ox + fl((this.size - w) / 2);
    if (y === null) y = this.oy + this.size - h - 10;
    this.paint.rect([20, 14, 10, 215], x, y, w, h, 8);
    this.paint.blit(surf, x + 12, y + 7);
  }

  // The opening the game on the board has followed ('' if none), looked up
  // once per position
  openingName() {
    const moves = this.new.moveLog.length;
    if (!this.openingAt || this.openingAt[0] !== this.new || this.openingAt[1] !== moves) {
      this.openingAt = [this.new, moves];
      this.opening = this.new.opening();
    }
    return this.opening;
  }

  // Show the opening's name and the latest moves in the page title
  updateCaption() {
    let text;
    if (this.browsing) {
      text = 'Chess  |  Saved Games';
    } else if (this.m) {
      text = 'Chess';
    } else if (this.reviewing) {
      const opening = this.openingName();
      text = 'Chess  |  Game Review' + (opening ? `  |  ${opening}` : '');
    } else {
      const moves = this.new.moveText().split(' ').filter(Boolean);
      const recent = moves.slice(-9).join(' ');   // the last few moves fit in the title
      const opening = this.openingName();
      text = 'Chess' + (opening ? `  |  ${opening}` : '') + (recent ? `  |  ${recent}` : '');
    }
    if (text !== this.caption) {
      document.title = text;
      this.caption = text;
    }
  }

  // ── Telling the site ──────────────────────────────────────────────────

  // 'You' and 'The AI' against the computer; 'White' and 'Black' between two players
  sideName(white) {
    if (this.aiDepth === 0) return white ? 'White' : 'Black';
    return white === this.side ? 'You' : 'The AI';
  }

  // The game in a few words, for advice: the position (FEN), whose move it
  // is, who plays what and the latest moves
  siteState() {
    const log = this.new.moveLog, from = Math.max(0, log.length - 8);
    const recent = log.slice(from).map((move, i) => {
      const ply = from + i;   // even half-moves are White's
      return (ply % 2 === 0 ? `${ply / 2 + 1}. ` : i === 0 ? `${(ply + 1) / 2}... ` : '') + move.san;
    }).join(' ');
    const level = LEVELS[this.aiLevel];
    const who = this.aiDepth === 0 ? 'Two players on one board'
      : `You play ${this.side ? 'White' : 'Black'} against the AI (level ${this.aiLevel}, ${level.name}, about ${level.elo} Elo)`;
    return `FEN ${this.new.fen()}. ${this.whiteTurn ? 'White' : 'Black'} to move. ${who}. Last moves: ${recent || 'none yet'}.`;
  }

  siteStart() {
    const moves = this.new.moveLog.length, choice = CLOCK_CHOICES[this.clockSetting];
    const clock = choice ? `${Math.floor(choice[0] / 60)} min${choice[1] ? ` +${choice[1]} s a move` : ''} clock` : 'no clock';
    const level = LEVELS[this.aiLevel];
    const detail = this.aiDepth === 0 ? { mode: 'two players', clock }
      : { mode: 'ai', colour: this.side ? 'white' : 'black', level: this.aiLevel, levelName: level.name, elo: level.elo, clock };
    detail.text = (moves ? `Carried on a game ${Math.ceil(moves / 2)} moves in` : 'New game')
      + (this.aiDepth === 0 ? `, two players, ${clock}.`
        : ` against the AI at level ${this.aiLevel} (${level.name}, about ${level.elo} Elo): you play ${this.side ? 'White' : 'Black'}, ${clock}.`);
    detail.state = this.siteState();
    return detail;
  }

  // 'You played Bxf7+ (a capture, check)'
  describeMove(move, white) {
    const san = move.san || '', notes = [];
    if (san.startsWith('O-O')) notes.push(san.startsWith('O-O-O') ? 'castling long' : 'castling short');
    if (san.includes('x')) notes.push('a capture');
    if (san.includes('=')) notes.push(`promoting to a ${{ Q: 'queen', R: 'rook', B: 'bishop', N: 'knight' }[move.promotion]}`);
    if (san.endsWith('#')) notes.push('checkmate');
    else if (san.endsWith('+')) notes.push('check');
    return `${this.sideName(white)} played ${san}` + (notes.length ? ` (${notes.join(', ')})` : '');
  }

  siteOver() {
    const result = this.forcedResult || this.new.result();
    const [headline, how] = this.gameOverText || ['Game over', ''];
    const outcome = result === '1-0' || result === '0-1' ? ((result === '1-0') === this.side ? 'win' : 'lose') : 'draw';
    const moves = Math.ceil(this.new.moveLog.length / 2);
    const text = headline + (!how ? '' : how.startsWith('by ') ? ` ${how}` : `, ${how}`) + ` after ${moves} moves`
      + (this.aiDepth === 0 ? '.' : `: you ${{ win: 'won', lose: 'lost', draw: 'drew' }[outcome]}.`);
    return { result: outcome, pgn: result, how, moves, text, state: this.siteState() };
  }

  // Each frame of a game: tell the site's game player (if the game is in one)
  // that a game started, the moves played or taken back since it last heard
  // (at most once a second: moves made meanwhile go together), and the end
  tellSiteNews() {
    if (window.parent === window) return;
    const game = this.new, moves = game.moveLog.length, now = this.now();
    let told = this.siteTold;
    if (!told || told.game !== game) {
      told = this.siteTold = { game, moves, at: 0, over: false };
      tellSite('start', this.siteStart());
    }
    if (moves !== told.moves && (now - told.at >= 1000 || (this.gameEnded && !told.over))) {
      let text;
      if (moves > told.moves) {
        text = game.moveLog.slice(told.moves).map((move, i) => this.describeMove(move, (told.moves + i) % 2 === 0))
          .map((part, i) => (i ? part.replace(/^(The|You) /, (word) => word.toLowerCase()) : part)).join(', then ') + '.';
      } else {
        const n = told.moves - moves;
        text = `${this.aiDepth === 0 ? 'Took' : 'You took'} back ${n === 1 ? 'a move' : `${n} moves`}.`;
      }
      tellSite('progress', { text, moves: game.moveLog.slice(Math.min(moves, told.moves)).map((m) => m.san), state: this.siteState() });
      told.moves = moves;
      told.at = now;
    }
    if (this.gameEnded && !told.over) tellSite('over', this.siteOver());
    told.over = this.gameEnded;   // undo after the end carries the game on
  }

  // ── Main loop ─────────────────────────────────────────────────────────

  handleEvents() {
    const side = this.side;
    for (const e of this.events.splice(0)) {
      if (e.type === 'rightclick') {
        this.clearSelection();   // also puts back a piece that was being dragged
      } else if (e.type === 'dragcancel') {
        this.dropDrag();   // the pointer or the page went away mid-drag
      } else if (this.dragging && e.type === 'key' && e.key === 'Escape') {
        this.dropDrag();   // Escape puts a dragged piece back (it does not leave the game)
      } else if (this.browsing && e.type === 'wheel') {
        this.saveScroll = Math.max(0, this.saveScroll - e.y);
      } else if (this.browsing && e.type === 'key') {
        if (e.key === 'Escape' || e.key === 'q') this.closeSaves();   // back to wherever it was opened from
        else if (e.key === 'ArrowUp') this.moveSaveSelection(-1);
        else if (e.key === 'ArrowDown') this.moveSaveSelection(1);
        else if (e.key === 'Enter' && this.saves.length) this.continueSave(this.selectedSave());
        else if (e.key === 'Delete') this.deleteSave();
      } else if (this.m && e.type === 'wheel') {
        this.setLevel(this.aiLevel + (e.y > 0 ? 1 : -1));
      } else if (this.m && e.type === 'key' && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
        this.setLevel(this.aiLevel + (e.key === 'ArrowRight' ? 1 : -1));
      } else if (e.type === 'key' && e.key === 'm') {
        this.sounds.enabled = !this.sounds.enabled;
        this.toast(this.sounds.enabled ? 'Sound: on' : 'Sound: off', 1500);
      } else if (e.type === 'key' && (e.key === 'q' || e.key === 'Escape')) {
        this.goToMenu();
      } else if (e.type === 'key' && this.reviewing) {
        if (e.key === 'ArrowLeft') this.reviewStep(-1);
        else if (e.key === 'ArrowRight') this.reviewStep(1);
        else if (e.key === 'Home' || e.key === 'ArrowUp') this.reviewJump(false);
        else if (e.key === 'End' || e.key === 'ArrowDown') this.reviewJump(true);
        else if (e.key === ' ') this.reviewTogglePlay();
        else if (e.key === 's') this.saveReview();
      } else if (e.type === 'key' && !this.m) {
        if (e.key === 'ArrowLeft') this.undo(side);
        else if (e.key === 'ArrowRight') this.redo(side);
        else if (e.key === 'r') this.resign();
        else if (e.key === 'd') this.offerDraw();
        else if (e.key === 's') this.save();
        else if (e.key === 'l') this.load();
        else if (e.key === 'f' && this.aiDepth === 0) {
          this.flip = !this.flip;
          this.toast(this.flip ? 'Flip board: on' : 'Flip board: off', 1500);
        }
      }
    }
  }

  // Play the sound of the latest move when a move has just been played (or
  // stepped to in Game Review). Taking moves back, and a board that was just
  // set up or loaded, are silent.
  moveSound() {
    const moves = this.new.moveLog.length;
    const before = this.soundAt;
    this.soundAt = [this.new, moves];
    if (before && before[0] === this.new && moves > before[1]) {
      this.sounds.play(soundForMove(this.new.moveLog[moves - 1].san));
    }
  }

  // One frame: handle input, run the game, draw everything
  frame(dtMs = 16) {
    const pressed = this.mouse.down;
    this.click = pressed && !this.mbhold;   // only a new press counts
    this.mbhold = pressed;
    this.handleEvents();
    this.fitBrowser();
    const side = this.side;
    if (this.dragFrom && (this.browsing || this.m || this.reviewing || this.gameEnded || this.isAITurn(side))) {
      this.dropDrag();   // pieces can only be dragged while it is your move
    }
    if (this.browsing) {
      this.drawSaves();
      // just above the buttons, clear of the list
      this.drawToast(this.saveButtonsTop - this.small.getHeight() - 26);
    } else if (this.m) {
      this.menu(dtMs);
      this.drawToast();
    } else if (this.reviewing) {
      this.updateReviewPlayback(dtMs);
      this.drawBoard(side);
      this.drawReviewMarks();
      if (this.reviewIndex === 0) this.drawReviewSummary();
      this.reviewBar();
      this.drawPanel();
      this.drawToast();
      this.moveSound();
    } else {
      this.tickClock(dtMs);
      this.drawBoard(side);
      if (!this.gameEnded) {
        if (this.isAITurn(side)) this.updateAI(side);
        else this.select(side);
      }
      this.moveSound();   // before the game-over check, so mate sounds like: move, then the end
      this.checkGameOver();
      this.tellSiteNews();
      if (this.gameEnded) this.drawGameOver();
      this.statusBar();
      this.drawPanel();
      this.drawDragged();
      this.drawToast();
    }
    this.updateCaption();
    this.autosave();   // for carrying on in a new tab
  }

  // Wire up the mouse, touch and keyboard, and start drawing
  start() {
    const canvas = this.canvas;
    const at = (event) => {
      const box = canvas.getBoundingClientRect();
      this.mouse.x = fl((event.clientX - box.left) * canvas.width / box.width);
      this.mouse.y = fl((event.clientY - box.top) * canvas.height / box.height);
    };
    canvas.addEventListener('pointerdown', (event) => {
      this.sounds.unlock();
      event.preventDefault();
      if (!event.isPrimary) return;   // a second finger must not grab what the first is dragging
      at(event);
      if (event.button === 2) this.events.push({ type: 'rightclick' });
      else if (event.button === 0) {
        this.mouse.down = true;
        this.pressSeen = false;
        // keep hearing about this press until it ends, even if a drag leaves the game's part of the page
        try { canvas.setPointerCapture(event.pointerId); } catch (error) { /* an old browser: no matter */ }
      }
    });
    window.addEventListener('pointermove', (event) => {
      if (!event.isPrimary) return;
      at(event);
      // the right button pressed while the left one is held (mid-drag) arrives as a "move"
      if (event.button === 2 && (event.buttons & 2)) this.events.push({ type: 'rightclick' });
    });
    const release = (event) => {
      if (!event.isPrimary) return;
      at(event);
      // A tap can go down and up between two frames: keep it until a frame has seen it
      if (this.pressSeen) this.mouse.down = false; else this.releaseWaiting = true;
    };
    // Dragging ends without a move when the browser takes the pointer away
    // (pointercancel) or the page stops being the one in use (blur)
    const cancelDrag = () => this.events.push({ type: 'dragcancel' });
    window.addEventListener('pointerup', release);
    window.addEventListener('pointercancel', (event) => { if (event.isPrimary) cancelDrag(); release(event); });
    window.addEventListener('blur', cancelDrag);
    canvas.addEventListener('contextmenu', (event) => event.preventDefault());
    canvas.addEventListener('wheel', (event) => {
      this.events.push({ type: 'wheel', y: event.deltaY < 0 ? 1 : -1 });
      event.preventDefault();
    }, { passive: false });
    window.addEventListener('keydown', (event) => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      this.sounds.unlock();
      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
      this.events.push({ type: 'key', key });
      if (key.startsWith('Arrow') || key === ' ' || key === 'Home' || key === 'End') event.preventDefault();
    });

    let last = performance.now();
    const tick = (time) => {
      const dt = Math.min(250, Math.max(0, time - last));   // a hidden tab doesn't eat the clock
      last = time;
      this.frame(dt);
      this.pressSeen = true;
      if (this.releaseWaiting) { this.releaseWaiting = false; this.mouse.down = false; }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }
}
