// Loaded by the web version's page (build_web.py adds the <script> tags).
// Gives the Python game the C++ engine: window.chessRules answers rules
// questions at once, and window.chessEngine is a polling interface to the
// engine's Web Worker, which runs the AI searches. Python can't be called back from
// JavaScript easily, and the game loop runs every frame anyway, so it asks
// "is the answer there yet?" each frame. Everything crosses as text (JSON).
(function () {
  'use strict';
  const state = { status: 'loading', results: {}, nextId: 1, requests: 0, answers: 0, last: null };
  let worker = null;
  try {
    worker = new Worker('chess_engine_worker.js');
    worker.onmessage = (event) => {
      const message = event.data;
      if ('ready' in message) {
        state.status = message.ready ? 'ready' : 'error: ' + message.error;
        return;
      }
      state.answers++;
      state.last = message;
      state.results[message.id] = JSON.stringify(message);
    };
    worker.onerror = (event) => {
      state.status = 'error: ' + (event.message || 'the engine worker failed to load');
    };
  } catch (error) {
    state.status = 'error: ' + error;
  }

  // The rules run on the page itself (answers are needed at once, every
  // frame); only AI searches go to the worker. The same engine is loaded a
  // second time here: chess_engine.js and chess_engine_api.js are added to the
  // page before this file by build_web.py.
  const rules = { status: 'loading', api: null, calls: 0 };
  try {
    createChessEngine().then((module) => {
      rules.api = chessEngineApi(module);
      rules.status = 'ready';
    }).catch((error) => { rules.status = 'error: ' + error; });
  } catch (error) {
    rules.status = 'error: ' + error;
  }

  // What Python calls for the rules (see engine_web.Game). `game` is a number
  // from create(); every answer is a number or text.
  window.chessRules = {
    status: function () { return rules.status; },
    create: function () { return rules.api.create(); },
    free: function (game) { rules.api.free(game); },
    setFen: function (game, fen) { return rules.api.setFen(game, fen) ? 1 : 0; },
    fen: function (game) { return rules.api.fen(game); },
    board: function (game) { return rules.api.board(game); },
    whiteToMove: function (game) { return rules.api.whiteToMove(game) ? 1 : 0; },
    // 'quiet squares|capture squares', each a comma-separated list
    legalFrom: function (game, from) {
      const moves = rules.api.legalFrom(game, from);
      return moves.quiet.join(',') + '|' + moves.captures.join(',');
    },
    // comma-separated from * 64 + to
    legalAll: function (game) { return rules.api.legalAll(game).map((m) => m[0] * 64 + m[1]).join(','); },
    hasLegalMove: function (game) { return rules.api.hasLegalMove(game) ? 1 : 0; },
    inCheck: function (game, white) { return rules.api.inCheck(game, white) ? 1 : 0; },
    move: function (game, from, to, promotion) { return rules.api.move(game, from, to, promotion) ? 1 : 0; },
    revert: function (game) { return rules.api.revert(game) ? 1 : 0; },
    result: function (game) { return rules.api.result(game); },
    perft: function (game, depth) { return rules.api.perft(game, depth); },
    evaluate: function (game) { return rules.api.evaluate(game); },
    opening: function (game) { return rules.api.opening(game); },
    // A search right here on the page (it freezes the page while it runs, so
    // only for very short ones); limits and the answer are JSON text.
    search: function (game, limits) { return JSON.stringify(rules.api.search(game, JSON.parse(limits))); },
  };

  // Count the calls, so a test can see that the game really uses these rules
  for (const name of Object.keys(window.chessRules)) {
    if (name === 'status') continue;
    const call = window.chessRules[name];
    window.chessRules[name] = function () { rules.calls++; return call.apply(null, arguments); };
  }

  window.chessEngine = {
    // 'loading', 'ready', or 'error: ...'
    status: function () { return state.status; },
    // json: {moves, fen, limits} as described in chess_engine_worker.js. Returns a request number.
    request: function (json) {
      const message = JSON.parse(json);
      message.id = state.nextId++;
      state.requests++;
      worker.postMessage(message);
      return message.id;
    },
    // The answer as JSON text, or '' if it isn't there yet. An answer is handed out once.
    poll: function (id) {
      const text = state.results[id];
      if (text === undefined) return '';
      delete state.results[id];
      return text;
    },
    // For tests and debugging: how many searches were asked for / answered, the last answer,
    // and how many rules questions the page's own engine has answered
    stats: function () {
      return JSON.stringify({ status: state.status, requests: state.requests, answers: state.answers, last: state.last,
                              rules: rules.status, ruleCalls: rules.calls });
    },
  };
})();
