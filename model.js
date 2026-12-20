// The web version's game record, saved games and Game Review grading.
// This is the JavaScript twin of game.py, savegames.py and review.py: the C++
// engine (WebAssembly, through chess_engine_api.js) decides the rules, and the
// code here keeps the move list, notation, PGN, and the browser's saved games.
//
// Squares are names like 'e4' here; the engine uses numbers 0..63 (a8 = 0).
'use strict';

const ChessModel = (function () {
  let api = null;                       // set by init(): the engine on this page

  const index = (name) => (56 - name.charCodeAt(1)) * 8 + (name.charCodeAt(0) - 97);
  const squareName = (i) => 'abcdefgh'[i % 8] + (8 - (i >> 3));
  const isWhite = (letter) => letter !== ' ' && letter === letter.toUpperCase();
  const pad2 = (n) => String(n).padStart(2, '0');

  // ---------------------------------------------------------------- the game

  class Game {
    constructor() {
      this.g = api.create();
      this.moveLog = [];        // {start, end, san, promotion} of every move played
      this.redoStack = [];      // undone moves, most recent last
      this.loadedResult = null; // the Result header of a game loaded from PGN
      this._cells = null;
    }

    free() {
      if (this.g) api.free(this.g);
      this.g = 0;
    }

    // The 64 squares as one string, a8 first; ' ' = empty
    get cells() {
      if (this._cells === null) this._cells = api.board(this.g);
      return this._cells;
    }

    get whiteTurn() { return api.whiteToMove(this.g); }
    name(square) { return this.cells[index(square)]; }
    // 0 = empty, 1 = White, 2 = Black
    colour(square) {
      const letter = this.name(square);
      return letter === ' ' ? 0 : isWhite(letter) ? 1 : 2;
    }

    // Legal moves of the piece on `square`: [moves to empty squares, captures]
    legalFiltered(square) {
      const moves = api.legalFrom(this.g, index(square));
      return [moves.quiet.map(squareName), moves.captures.map(squareName)];
    }

    legalMoves() { return api.legalAll(this.g).map(([from, to]) => [squareName(from), squareName(to)]); }

    isLegal(start, end) {
      const [quiet, captures] = this.legalFiltered(start);
      return quiet.includes(end) || captures.includes(end);
    }

    isPromotion(start, end) {
      const piece = this.name(start);
      return (piece === 'P' && end[1] === '8') || (piece === 'p' && end[1] === '1');
    }

    // Standard notation for a move about to be played: 'e4', 'Nf3', 'exd5',
    // 'Nbd7', 'O-O', 'e8=N', 'Qh5+', 'Qf7#'. suffix=false leaves off + and #.
    notation(start, end, promotion = 'Q', suffix = true) {
      const cells = this.cells;
      const piece = cells[index(start)];
      const kind = piece.toUpperCase();
      let text;
      if (kind === 'K' && Math.abs(end.charCodeAt(0) - start.charCodeAt(0)) === 2) {
        text = end[0] === 'g' ? 'O-O' : 'O-O-O';
      } else if (kind === 'P') {
        const capture = start[0] !== end[0];      // a pawn only changes file by capturing
        text = (capture ? start[0] + 'x' : '') + end;
        if (end[1] === '1' || end[1] === '8') text += '=' + promotion.toUpperCase();
      } else {
        text = kind;
        // Another identical piece that could also go there? Then say which one.
        const rivals = api.legalAll(this.g)
          .filter(([from, to]) => to === index(end) && from !== index(start) && cells[from] === piece)
          .map(([from]) => squareName(from));
        if (rivals.length) {
          if (rivals.every((sq) => sq[0] !== start[0])) text += start[0];
          else if (rivals.every((sq) => sq[1] !== start[1])) text += start[1];
          else text += start;
        }
        text += (cells[index(end)] !== ' ' ? 'x' : '') + end;
      }
      if (suffix && api.move(this.g, index(start), index(end), promotion)) {
        const result = api.result(this.g);
        if (result === 1 || result === 2) text += '#';
        else if (api.inCheck(this.g, api.whiteToMove(this.g))) text += '+';
        api.revert(this.g);
      }
      return text;
    }

    // Play a move; promotion is 'Q', 'R', 'B' or 'N'. False if it isn't legal.
    move(start, end, promotion = 'Q') {
      promotion = 'QRBN'.includes((promotion || 'Q').toUpperCase()) ? promotion.toUpperCase() : 'Q';
      if (!this.isLegal(start, end)) return false;
      const san = this.notation(start, end, promotion);
      if (!api.move(this.g, index(start), index(end), promotion)) return false;
      this._cells = null;
      this.moveLog.push({ start, end, san, promotion });
      this.redoStack = [];
      return true;
    }

    back() {
      if (!this.moveLog.length || !api.revert(this.g)) return false;
      this._cells = null;
      this.redoStack.push(this.moveLog.pop());
      return true;
    }

    forward() {
      if (!this.redoStack.length) return false;
      const move = this.redoStack.pop();
      if (!move.san) move.san = this.notation(move.start, move.end, move.promotion);   // a redo list read back from storage
      if (!api.move(this.g, index(move.start), index(move.end), move.promotion)) {
        this.redoStack.push(move);
        return false;
      }
      this._cells = null;
      this.moveLog.push(move);
      return true;
    }

    inCheck(white) { return api.inCheck(this.g, white); }

    locateKing(white) {
      const at = this.cells.indexOf(white ? 'K' : 'k');
      return at < 0 ? null : squareName(at);
    }

    // PGN result: '1-0', '0-1', '1/2-1/2', or '*' while the game is going
    result() {
      return ['*', '1-0', '0-1', '1/2-1/2'][api.result(this.g)];
    }

    // True when neither side could ever mate: K v K, K+N v K, K+B v K, or only
    // bishops that all stand on the same colour of square
    insufficientMaterial() {
      const others = [];
      for (let i = 0; i < 64; i++) {
        const p = this.cells[i];
        if (p !== ' ' && p !== 'K' && p !== 'k') others.push([p.toUpperCase(), ((i >> 3) + (i % 8)) % 2]);
      }
      if (others.length <= 1) return others.every(([p]) => p === 'N' || p === 'B');
      return others.every(([p]) => p === 'B') && new Set(others.map(([, colour]) => colour)).size === 1;
    }

    // Why a drawn game is a draw
    drawReason() {
      if (Number(api.fen(this.g).split(' ')[4]) >= 100) return 'fifty-move rule';
      if (this.insufficientMaterial()) return 'no mating material';
      if (!api.hasLegalMove(this.g)) return 'stalemate';
      return 'threefold repetition';
    }

    // Whether one side has enough material to ever give mate (for time-outs)
    canMate(white) {
      const pieces = [...this.cells].filter((p) => p !== ' ' && p.toUpperCase() !== 'K' && isWhite(p) === white)
        .map((p) => p.toUpperCase());
      return pieces.some((p) => 'PRQ'.includes(p)) || pieces.length >= 2;
    }

    fen() { return api.fen(this.g); }
    opening() { return this.moveLog.length ? api.opening(this.g) : ''; }
    // The game so far as the engine wants it: [[from, to, 'q'], ...]
    engineMoves() { return this.moveLog.map((m) => [index(m.start), index(m.end), m.promotion.toLowerCase()]); }

    // '1. e4 e5 2. Nf3'
    moveText() {
      const parts = [];
      this.moveLog.forEach((move, i) => {
        if (i % 2 === 0) parts.push(`${i / 2 + 1}.`);
        parts.push(move.san);
      });
      return parts.join(' ');
    }

    // The game as a PGN file, which other chess programs can open
    toPGN(result, white = 'White', black = 'Black', extra = {}) {
      result = result || this.result();
      const now = new Date();
      const headers = [['Event', 'Casual game'], ['Site', 'Local'],
        ['Date', `${now.getFullYear()}.${pad2(now.getMonth() + 1)}.${pad2(now.getDate())}`], ['Round', '-'],
        ['White', white], ['Black', black], ['Result', result],
        ['Time', `${pad2(now.getHours())}:${pad2(now.getMinutes())}:${pad2(now.getSeconds())}`],
        ...Object.entries(extra)];
      const head = headers.map(([key, value]) => `[${key} "${value}"]\n`).join('');
      return `${head}\n${(this.moveText() + ' ' + result).trim()}\n`;
    }

    // Load a game from PGN text, replaying every move through the rules.
    // Throws an Error on a move that isn't legal.
    static fromPGN(text) {
      if (/\[\s*FEN\s/.test(text)) throw new Error("games from a custom start position (FEN) aren't supported");
      let body = text.replace(/\[[^\]]*\]/g, ' ');              // headers
      body = body.replace(/\{[^}]*\}|;[^\n]*/g, ' ');           // comments
      while (/\([^()]*\)/.test(body)) body = body.replace(/\([^()]*\)/g, ' ');   // side variations
      body = body.replace(/\$\d+|\d+\.(\.\.)?/g, ' ');          // annotations, move numbers
      const game = new Game();
      const header = text.match(/\[\s*Result\s+"([^"]*)"\s*\]/);
      game.loadedResult = header ? header[1] : null;
      for (const token of body.split(/\s+/).filter(Boolean)) {
        if (['1-0', '0-1', '1/2-1/2', '*'].includes(token)) break;
        let want = token.replace(/[+#!?]+$/, '').replace('0-0-0', 'O-O-O').replace('0-0', 'O-O');
        let promotion = 'Q';
        const piece = want.match(/=?([QRBN])$/);
        if (piece && /^[a-h](x[a-h])?[18]/.test(want)) {
          promotion = piece[1];
          want = want.slice(0, piece.index) + '=' + piece[1];
        }
        const found = game.legalMoves().find(([start, end]) => game.notation(start, end, promotion, false) === want);
        if (!found) {
          game.free();
          throw new Error(`illegal or unreadable move '${token}' after: ${game.moveText() || 'start'}`);
        }
        game.move(found[0], found[1], promotion);
      }
      return game;
    }
  }

  // ------------------------------------------------------------- saved games
  // One PGN per game, kept in the browser's localStorage under
  // 'chess-save:<file name>'. Extra headers let a game resume where it stopped:
  // Mode, AILevel (with AILevels: how many levels the dial had), Player,
  // TimeControl, WhiteClock / BlackClock.

  const STORAGE_PREFIX = 'chess-save:';
  const MODES = { 0: '2 Player', 1: 'AI Easy', 2: 'AI Medium', 3: 'AI Hard' };
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  function headersOf(text) {
    const headers = {};
    for (const match of text.matchAll(/\[\s*(\w+)\s+"([^"]*)"\s*\]/g)) headers[match[1]] = match[2];
    return headers;
  }

  function countMoves(text) {
    let body = text.replace(/\[[^\]]*\]|\{[^}]*\}|;[^\n]*/g, ' ');
    while (/\([^()]*\)/.test(body)) body = body.replace(/\([^()]*\)/g, ' ');
    body = body.replace(/\$\d+|\d+\.(\.\.)?/g, ' ');
    return body.split(/\s+/).filter((t) => t && !['1-0', '0-1', '1/2-1/2', '*'].includes(t)).length;
  }

  class SaveInfo {
    constructor(path, text) {
      const h = headersOf(text);
      this.path = path;
      this.headers = h;
      this.white = h.White || 'White';
      this.black = h.Black || 'Black';
      this.result = h.Result || '*';
      this.moves = countMoves(text);
      const when = `${h.Date || ''} ${h.Time || '00:00:00'}`.match(/^(\d+)\.(\d+)\.(\d+) (\d+):(\d+):(\d+)$/);
      this.saved = when ? new Date(+when[1], +when[2] - 1, +when[3], +when[4], +when[5], +when[6]) : new Date(0);
    }

    // The old three-step AI setting (0 = two players)
    get mode() {
      const found = Object.keys(MODES).find((level) => MODES[level] === this.headers.Mode);
      return found ? Number(found) : 0;
    }
    // The AI's dial level (1-10), or null if the save doesn't say
    get level() {
      const level = parseInt(this.headers.AILevel, 10);
      if (Number.isNaN(level)) return null;
      if ('AILevels' in this.headers) return level;
      // saved with the old ten-level dial: the nearest of today's levels in strength
      const fromTen = (window.CHESS_CONFIG || {}).levelFromTen || {};
      return fromTen[level] || null;
    }
    get playerWhite() { return (this.headers.Player || 'White') !== 'Black'; }
    // [white seconds, black seconds] left, or null if there was no clock
    get clocks() {
      const white = parseFloat(this.headers.WhiteClock), black = parseFloat(this.headers.BlackClock);
      return Number.isNaN(white) || Number.isNaN(black) ? null : [white, black];
    }
    get timeControl() {
      // '300' or '300+3' -> [seconds per side, seconds added per move]; null if there was no clock
      const [base, increment] = String(this.headers.TimeControl || '').split('+').map((n) => parseInt(n, 10));
      return Number.isNaN(base) ? null : [base, Number.isNaN(increment) || increment === undefined ? 0 : increment];
    }
    describe() {
      const full = (this.moves + 1) >> 1;
      return `${this.white} vs ${this.black}, ${full} move${full !== 1 ? 's' : ''}`;
    }
    resultText() {
      return { '1-0': 'White won', '0-1': 'Black won', '1/2-1/2': 'Draw' }[this.result] || 'In progress';
    }
    // '09 Dec 2026  14:05'
    when() {
      const d = this.saved;
      return `${pad2(d.getDate())} ${MONTHS[d.getMonth()]} ${d.getFullYear()}  ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
    }
  }

  const saves = {
    // Every saved game, newest first. Throws if the browser blocks storage.
    list() {
      const found = [];
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        if (key && key.startsWith(STORAGE_PREFIX)) {
          found.push(new SaveInfo(key.slice(STORAGE_PREFIX.length), localStorage.getItem(key) || ''));
        }
      }
      return found.sort((a, b) => b.saved - a.saved || (a.path < b.path ? 1 : -1));
    },

    // The game as the PGN text of a save, with the headers described above
    pgn(game, result, white, black, mode, playerWhite, timeControl, clocks, level) {
      const extra = { Mode: MODES[mode] || '2 Player', Player: playerWhite ? 'White' : 'Black',
                      TimeControl: !timeControl ? '-' : timeControl[1] ? `${timeControl[0]}+${timeControl[1]}` : String(timeControl[0]) };
      if (mode && level) { extra.AILevel = String(level); extra.AILevels = '6'; }
      if (clocks && clocks[0] !== null) {
        extra.WhiteClock = clocks[0].toFixed(1);
        extra.BlackClock = clocks[1].toFixed(1);
      }
      return game.toPGN(result, white, black, extra);
    },

    exists(path) { return localStorage.getItem(STORAGE_PREFIX + path) !== null; },

    // Write the game under `path` (a new name if null) and return the path.
    // details: [result, white, black, mode, playerWhite, timeControl, clocks, level]
    save(game, path, details) {
      if (!path) {
        const now = new Date();
        const base = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}_`
          + `${pad2(now.getHours())}-${pad2(now.getMinutes())}-${pad2(now.getSeconds())}`;
        path = base + '.pgn';
        for (let n = 2; localStorage.getItem(STORAGE_PREFIX + path) !== null; n++) path = `${base}_${n}.pgn`;
      }
      localStorage.setItem(STORAGE_PREFIX + path, saves.pgn(game, ...details));
      return path;
    },

    // [the game, replayed through the rules; its summary]. Throws if it can't be read.
    load(path) {
      const text = localStorage.getItem(STORAGE_PREFIX + path);
      if (text === null) throw new Error('that game is no longer saved');
      return [Game.fromPGN(text), new SaveInfo(path, text)];
    },

    remove(path) { localStorage.removeItem(STORAGE_PREFIX + path); },
  };

  // ------------------------------------------------------------- game review
  // For each move the engine searches the position before it (best move and
  // score) and the position after the move played, one level shallower. The
  // difference, as lost winning chances, gives the move its label and accuracy.
  // The win% and accuracy formulas are the ones lichess publishes.

  const REVIEW_DEPTH = 5;
  // [label, most winning-chance % the move may lose], best first
  const LABELS = [['Best', 0.5], ['Excellent', 2], ['Good', 5], ['Inaccuracy', 10], ['Mistake', 15], ['Blunder', 101]];
  const COLOURS = {
    Best: [129, 182, 76], Excellent: [129, 182, 76], Good: [149, 183, 118],
    Inaccuracy: [247, 192, 69], Mistake: [229, 143, 42], Blunder: [202, 52, 49],
  };

  // White's chance of winning (0-100) for an evaluation in centipawns
  function winPercent(cp) {
    cp = Math.max(-10000, Math.min(10000, cp));
    return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * cp)) - 1);
  }

  const moveAccuracy = (drop) => Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * drop) - 3.1669));

  function classify(drop, playedBest) {
    if (playedBest) return 'Best';
    for (const [label, limit] of LABELS) if (drop < limit) return label;
    return 'Blunder';
  }

  // Grade the moves ([[start, end, promotion], ...]) one at a time.
  // ask(game, depth) -> Promise of {score, best: {start, end, promotion} or null}.
  // onReview(review) is called for each move; stopped() ends the review early.
  async function reviewMoves(moves, ask, onReview, stopped, depth = REVIEW_DEPTH) {
    const game = new Game();
    try {
      for (let ply = 0; ply < moves.length; ply++) {
        const [start, end, promotion] = moves[ply];
        const before = await ask(game, depth);
        if (stopped()) return;
        const white = game.whiteTurn;
        const san = game.notation(start, end, promotion);
        const best = before.best;
        const bestSan = best ? game.notation(best.start, best.end, best.promotion) : '';
        if (!game.move(start, end, promotion)) return;
        const after = await ask(game, depth - 1);
        if (stopped()) return;
        // Winning chances from the mover's point of view, before and after
        const chanceBefore = white ? winPercent(before.score) : 100 - winPercent(before.score);
        const chanceNow = white ? winPercent(after.score) : 100 - winPercent(after.score);
        const drop = Math.max(0, chanceBefore - chanceNow);
        const playedBest = (best !== null && best.start === start && best.end === end) || drop < LABELS[0][1];
        onReview({ ply, san, label: classify(drop, playedBest), evalBefore: before.score, evalAfter: after.score,
                   bestMove: best ? [best.start, best.end] : null, bestSan, drop,
                   accuracy: moveAccuracy(drop), white: ply % 2 === 0 });
      }
    } finally {
      game.free();
    }
  }

  // Average accuracy (0-100) of one side's moves, or null if it made none
  function accuracy(reviews, white) {
    const scores = reviews.filter((r) => r.white === white).map((r) => r.accuracy);
    return scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null;
  }

  // How many moves each side made of each label: [[label, white, black], ...]
  function summary(reviews) {
    return LABELS.map(([label]) => [label,
      reviews.filter((r) => r.label === label && r.white).length,
      reviews.filter((r) => r.label === label && !r.white).length]);
  }

  // Short evaluation: '0.4', '-1.2' (positive = White better), or 'Mate'
  function evalText(cp) {
    if (Math.abs(cp) >= 90000) return cp > 0 ? 'Mate' : '-Mate';
    return (cp / 100).toFixed(1);
  }

  return {
    init(engineApi) { api = engineApi; },
    Game, saves, SaveInfo, index, squareName,
    reviewMoves, accuracy, summary, evalText, winPercent, LABELS, COLOURS, REVIEW_DEPTH,
  };
})();

if (typeof module !== 'undefined' && module.exports) module.exports = ChessModel;
