// Chess (lite): a small JavaScript front end for the C++ engine.
//
// The engine (WebAssembly) is loaded twice: here on the page for the rules
// (legal moves, check, mate - answered at once), and in a Web Worker for the
// computer's moves, so the page never freezes while it thinks. This file only
// draws the board and keeps the list of moves.
//
// Squares are numbers 0..63 = row * 8 + col with a8 = 0 and h1 = 63.
(function () {
  'use strict';

  const config = window.CHESS_LITE || {};
  const LEVELS = config.levels || { 4: { name: 'Medium', limits: { max_depth: 3, tie_margin: 15 } } };
  const SPRITE_COLUMN = { p: 0, r: 1, n: 2, b: 3, q: 4, k: 5 };
  const $ = (id) => document.getElementById(id);
  const squareName = (i) => 'abcdefgh'[i % 8] + (8 - (i >> 3));
  const isWhitePiece = (letter) => letter !== ' ' && letter === letter.toUpperCase();

  let api = null;          // the engine on this page (chess_engine_api.js)
  let game = 0;            // the game inside it
  let worker = null;       // the engine in a Web Worker, for the computer's moves
  let workerState = 'loading';   // 'loading', 'ready' or 'failed'

  const state = {
    mode: 'ai',            // 'ai' or 'two'
    human: 'white',        // the side you play against the computer
    level: Number(config.defaultLevel) || 4,
    flipped: false,
    moves: [],             // played: {from, to, promotion, san}
    redo: [],              // undone moves, most recent last
    selected: -1,
    targets: { quiet: [], captures: [] },
    pendingPromotion: null,
    thinking: false,
    searchId: 0,           // goes up whenever the position changes: late answers are ignored
    sound: true,
    sounds: [],            // names of the sounds played, newest last (for tests)
  };

  // ---------- Sound ----------
  // Made on the spot with the browser's audio (no files): a low knock for a
  // move, like the full version's sounds.

  let audio = null;

  function note(frequency, start, length, volume, endFrequency) {
    const oscillator = audio.createOscillator();
    const gain = audio.createGain();
    const t = audio.currentTime + start;
    oscillator.frequency.setValueAtTime(frequency, t);
    if (endFrequency) oscillator.frequency.exponentialRampToValueAtTime(endFrequency, t + length);
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(volume, t + 0.004);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + length);
    oscillator.connect(gain).connect(audio.destination);
    oscillator.start(t);
    oscillator.stop(t + length + 0.02);
  }

  const knock = (start, pitch, volume) => {
    note(190 * pitch, start, 0.12, 0.5 * volume, 120 * pitch);
    note(410 * pitch, start, 0.05, 0.18 * volume, 330 * pitch);
  };

  const SOUNDS = {
    move: () => knock(0, 1, 1),
    capture: () => { knock(0, 1.25, 1); knock(0.055, 0.85, 0.6); },
    castle: () => { knock(0, 1, 1); knock(0.11, 1.12, 0.9); },
    check: () => { knock(0, 1, 1); note(880, 0.05, 0.22, 0.16); note(1320, 0.05, 0.18, 0.06); },
    promote: () => { knock(0, 1, 1); note(660, 0.06, 0.14, 0.15); note(990, 0.16, 0.25, 0.15); },
    end: () => { note(523, 0, 0.5, 0.15); note(659, 0.16, 0.5, 0.15); note(784, 0.32, 0.8, 0.15); },
  };

  function sound(name) {
    if (!state.sound) return;
    state.sounds.push(name);
    if (state.sounds.length > 20) state.sounds.shift();
    try {
      // Browsers only allow sound after a click or key press; by the first move there has been one
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      if (audio.state === 'suspended') audio.resume();
      SOUNDS[name]();
    } catch (error) { /* no audio here: play silently */ }
  }

  function soundForMove(san) {
    if (/[+#]/.test(san)) return 'check';
    if (san.includes('=')) return 'promote';
    if (san.startsWith('O-O')) return 'castle';
    return san.includes('x') ? 'capture' : 'move';
  }

  // ---------- Reading the position ----------

  const board = () => api.board(game);
  const whiteToMove = () => api.whiteToMove(game);
  const gameOver = () => api.result(game) !== 0;
  const computerToMove = () => state.mode === 'ai' && !gameOver()
    && whiteToMove() !== (state.human === 'white');

  // Standard notation for a move, worked out before it is played
  function notation(from, to, promotion) {
    const cells = board();
    const piece = cells[from].toLowerCase();
    let text;
    if (piece === 'k' && Math.abs((to % 8) - (from % 8)) === 2) {
      text = to % 8 === 6 ? 'O-O' : 'O-O-O';
    } else {
      const capture = cells[to] !== ' ' || (piece === 'p' && from % 8 !== to % 8);
      if (piece === 'p') {
        text = (capture ? squareName(from)[0] + 'x' : '') + squareName(to);
        if (to < 8 || to >= 56) text += '=' + promotion.toUpperCase();
      } else {
        // Say which piece when another of the same kind could go there too
        const others = api.legalAll(game).filter(([f, t]) => t === to && f !== from && cells[f] === cells[from]);
        let which = '';
        if (others.length) {
          if (!others.some(([f]) => f % 8 === from % 8)) which = squareName(from)[0];
          else if (!others.some(([f]) => f >> 3 === from >> 3)) which = squareName(from)[1];
          else which = squareName(from);
        }
        text = piece.toUpperCase() + which + (capture ? 'x' : '') + squareName(to);
      }
    }
    return text;
  }

  function resultText() {
    const result = api.result(game);
    if (result === 1) return 'Checkmate. White wins';
    if (result === 2) return 'Checkmate. Black wins';
    if (!api.hasLegalMove(game)) return 'Draw: stalemate';
    if (Number(api.fen(game).split(' ')[4]) >= 100) return 'Draw: 50 moves without a capture or pawn move';
    const pieces = board().replace(/[ kK]/g, '');
    if (pieces.length <= 1 && !/[pqrPQR]/.test(pieces)) return 'Draw: not enough pieces left to mate';
    return 'Draw: the same position three times';
  }

  // ---------- Playing moves ----------

  function play(from, to, promotion) {
    promotion = (promotion || 'q').toLowerCase();
    let san = notation(from, to, promotion);
    if (!api.move(game, from, to, promotion)) return false;
    const result = api.result(game);
    if (result === 1 || result === 2) san += '#';
    else if (api.inCheck(game, whiteToMove())) san += '+';
    state.moves.push({ from, to, promotion, san });
    sound(soundForMove(san));
    if (result !== 0) sound('end');
    return true;
  }

  function positionChanged() {
    state.searchId++;
    state.thinking = false;
    state.selected = -1;
    state.targets = { quiet: [], captures: [] };
    state.pendingPromotion = null;
    draw();
    if (computerToMove() && state.redo.length === 0) askComputer();
  }

  function humanMove(from, to, promotion) {
    if (play(from, to, promotion)) state.redo = [];
    positionChanged();
  }

  function undo() {
    if (!state.moves.length) return;
    // Against the computer, go back to your own turn (your move and its answer)
    do {
      api.revert(game);
      state.redo.push(state.moves.pop());
    } while (state.mode === 'ai' && state.moves.length && whiteToMove() !== (state.human === 'white'));
    if (computerToMove()) state.redo = [];   // back at the computer's first move: it plays again
    positionChanged();
  }

  function redo() {
    if (!state.redo.length) return;
    do {
      const move = state.redo.pop();
      play(move.from, move.to, move.promotion);
    } while (state.mode === 'ai' && state.redo.length && computerToMove());
    positionChanged();
  }

  function newGame(mode) {
    state.mode = mode;
    state.human = $('side').value;
    state.flipped = mode === 'ai' && state.human === 'black';
    state.moves = [];
    state.redo = [];
    api.free(game);
    game = api.create();
    positionChanged();
  }

  // ---------- The computer ----------

  function askComputer() {
    const id = state.searchId;
    const limits = Object.assign({ seed: Math.floor(Math.random() * 4294967296) },
      (LEVELS[state.level] || LEVELS[4]).limits);
    const request = {
      id,
      moves: state.moves.map((m) => [m.from, m.to, m.promotion]),
      fen: api.fen(game),
      limits,
    };
    state.thinking = true;
    draw();
    if (worker && workerState !== 'failed') {
      worker.postMessage(request);   // a worker that is still loading answers once it is ready
    } else {
      // No worker (it failed to start): think here, after the board has been drawn
      setTimeout(() => {
        if (id !== state.searchId) return;
        const scratch = api.create();
        api.replay(scratch, request.moves, request.fen);
        const answer = api.search(scratch, limits);
        api.free(scratch);
        computerAnswer(Object.assign({ id, ok: true }, answer));
      }, 30);
    }
  }

  function computerAnswer(answer) {
    if (answer.id !== state.searchId) return;   // the position changed meanwhile (undo, new game)
    if (answer.ok && answer.from >= 0) play(answer.from, answer.to, answer.promotion || 'q');
    positionChanged();
  }

  function workerFailed() {
    workerState = 'failed';
    if (state.thinking) askComputer();   // the question went nowhere: think on the page instead
  }

  function startWorker() {
    try {
      worker = new Worker(config.worker || '../chess_engine_worker.js');
      worker.onmessage = (event) => {
        if ('ready' in event.data) {
          if (event.data.ready) workerState = 'ready';
          else workerFailed();
          return;
        }
        computerAnswer(event.data);
      };
      worker.onerror = workerFailed;
    } catch (error) {
      workerFailed();
    }
  }

  // ---------- Drawing ----------

  function pieceElement(letter) {
    const piece = document.createElement('span');
    piece.className = 'piece';
    const x = SPRITE_COLUMN[letter.toLowerCase()] * 20;   // 6 columns: 0%, 20% ... 100%
    piece.style.backgroundPosition = `${x}% ${isWhitePiece(letter) ? 0 : 100}%`;
    return piece;
  }

  const PIECE_NAMES = { p: 'pawn', r: 'rook', n: 'knight', b: 'bishop', q: 'queen', k: 'king' };

  function draw() {
    const cells = board();
    const last = state.moves[state.moves.length - 1];
    const over = gameOver();
    let checked = -1;
    if (api.inCheck(game, whiteToMove())) checked = cells.indexOf(whiteToMove() ? 'K' : 'k');

    const squares = $('board').children;
    for (let place = 0; place < 64; place++) {
      const index = state.flipped ? 63 - place : place;
      const square = squares[place];
      const letter = cells[index];
      const row = index >> 3, col = index % 8;
      square.dataset.index = index;
      square.className = 'square' + ((row + col) % 2 ? ' dark' : '')
        + (last && (index === last.from || index === last.to) ? ' last' : '')
        + (index === state.selected ? ' selected' : '')
        + (index === checked ? ' check' : '')
        + (state.targets.quiet.includes(index) ? ' target' : '')
        + (state.targets.captures.includes(index) ? ' capture' : '');
      square.setAttribute('aria-label', squareName(index) + (letter === ' ' ? '' :
        `, ${isWhitePiece(letter) ? 'white' : 'black'} ${PIECE_NAMES[letter.toLowerCase()]}`));
      square.textContent = '';
      if (letter !== ' ') square.appendChild(pieceElement(letter));
      // Coordinates along the left and bottom edges
      if (place % 8 === 0) square.appendChild(label('rank', squareName(index)[1]));
      if (place >= 56) square.appendChild(label('file', squareName(index)[0]));
    }

    let status;
    if (over) status = resultText();
    else if (state.thinking) status = 'The computer is thinking…';
    else status = (whiteToMove() ? 'White' : 'Black') + ' to move'
      + (checked >= 0 ? ' (check)' : '');
    $('status').textContent = status;
    $('opening').textContent = api.opening(game);   // e.g. "Sicilian Defence, Najdorf"; empty if unknown

    const list = $('moves');
    list.textContent = '';
    for (let i = 0; i < state.moves.length; i += 2) {
      const item = document.createElement('li');
      for (const move of state.moves.slice(i, i + 2)) {
        const text = document.createElement('span');
        text.textContent = move.san;
        item.appendChild(text);
      }
      list.appendChild(item);
    }
    list.scrollTop = list.scrollHeight;

    $('undo').disabled = state.moves.length === 0;
    $('redo').disabled = state.redo.length === 0;
    $('sound').textContent = state.sound ? 'Sound: on' : 'Sound: off';
    $('sound').setAttribute('aria-pressed', String(state.sound));
    $('level-text').textContent = `${state.level} ${(LEVELS[state.level] || {}).name || ''}`;
    document.title = state.moves.length
      ? `Chess (lite) | ${state.moves.length} move${state.moves.length === 1 ? '' : 's'}` : 'Chess (lite)';

    const chooser = $('promotion');
    chooser.hidden = !state.pendingPromotion;
    if (state.pendingPromotion && !chooser.children.length) {
      for (const letter of ['q', 'r', 'b', 'n']) {
        const button = document.createElement('button');
        button.type = 'button';
        button.dataset.piece = letter;
        button.setAttribute('aria-label', 'Promote to ' + PIECE_NAMES[letter]);
        chooser.appendChild(button);
      }
    }
    if (state.pendingPromotion) {
      for (const button of chooser.children) {
        button.textContent = '';
        button.appendChild(pieceElement(whiteToMove() ? button.dataset.piece.toUpperCase() : button.dataset.piece));
      }
    }
  }

  function label(kind, text) {
    const element = document.createElement('span');
    element.className = 'label ' + kind;
    element.textContent = text;
    return element;
  }

  // ---------- Input ----------

  function clickSquare(index) {
    if (gameOver() || state.thinking || computerToMove() || state.pendingPromotion) return;
    const cells = board();
    const isTarget = state.targets.quiet.includes(index) || state.targets.captures.includes(index);
    if (state.selected >= 0 && isTarget) {
      const from = state.selected;
      const promotes = cells[from].toLowerCase() === 'p' && (index < 8 || index >= 56);
      if (promotes) {
        state.pendingPromotion = { from, to: index };
        draw();
      } else {
        humanMove(from, index, 'q');
      }
      return;
    }
    const letter = cells[index];
    if (letter !== ' ' && isWhitePiece(letter) === whiteToMove() && index !== state.selected) {
      state.selected = index;
      state.targets = api.legalFrom(game, index);
    } else {
      state.selected = -1;
      state.targets = { quiet: [], captures: [] };
    }
    draw();
  }

  function setUp() {
    const boardElement = $('board');
    for (let i = 0; i < 64; i++) {
      const square = document.createElement('button');
      square.type = 'button';
      boardElement.appendChild(square);
    }
    boardElement.addEventListener('click', (event) => {
      const square = event.target.closest('.square');
      if (square) clickSquare(Number(square.dataset.index));
    });
    $('promotion').addEventListener('click', (event) => {
      const button = event.target.closest('button');
      const pending = state.pendingPromotion;
      if (button && pending) humanMove(pending.from, pending.to, button.dataset.piece);
      else if (!button) { state.pendingPromotion = null; draw(); }   // clicked beside the pieces: cancel
    });
    $('new-ai').addEventListener('click', () => newGame('ai'));
    $('new-two').addEventListener('click', () => newGame('two'));
    $('undo').addEventListener('click', undo);
    $('redo').addEventListener('click', redo);
    $('flip').addEventListener('click', () => { state.flipped = !state.flipped; draw(); });
    $('sound').addEventListener('click', () => {
      state.sound = !state.sound;
      remember();
      sound('move');   // so you hear what you switched on
      draw();
    });
    $('level').addEventListener('input', (event) => {
      state.level = Number(event.target.value);
      remember();
      draw();
    });
    $('side').addEventListener('change', () => { remember(); newGame(state.mode); });
    document.addEventListener('keydown', (event) => {
      if (event.target.matches('input, select')) return;
      if (event.key === 'ArrowLeft') undo();
      else if (event.key === 'ArrowRight') redo();
      else if (event.key === 'f' || event.key === 'F') { state.flipped = !state.flipped; draw(); }
      else if (event.key === 'Escape' && state.pendingPromotion) { state.pendingPromotion = null; draw(); }
    });
  }

  // Level and side are remembered between visits (when the browser allows it)
  function remember() {
    try {
      localStorage.setItem('chess-lite', JSON.stringify({ level: state.level, side: $('side').value, sound: state.sound }));
    } catch (error) { /* private window: fine */ }
  }

  function recall() {
    try {
      const saved = JSON.parse(localStorage.getItem('chess-lite') || '{}');
      if (LEVELS[saved.level]) state.level = saved.level;
      if (saved.side === 'white' || saved.side === 'black') $('side').value = saved.side;
      if (saved.sound === false) state.sound = false;
    } catch (error) { /* nothing saved */ }
    $('level').value = state.level;
  }

  // ---------- Start ----------

  if (typeof createChessEngine !== 'function' || typeof chessEngineApi !== 'function') {
    $('status').textContent = 'The chess engine is missing from this page.';
    return;
  }
  createChessEngine().then((module) => {
    api = chessEngineApi(module);
    game = api.create();
    setUp();
    recall();
    startWorker();
    newGame('ai');
    // For tests: a way to look inside
    window.chessLite = { state, fen: () => api.fen(game), result: () => api.result(game), worker: () => workerState };
  }).catch((error) => {
    $('status').textContent = 'The chess engine could not be loaded: ' + error;
  });
})();
