// Loaded by the web version's page (build_web.py adds the <script> tag).
// Starts the engine's Web Worker and gives the Python game a simple, polling
// interface to it: window.chessEngine. Python can't be called back from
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

  window.chessEngine = {
    // 'loading', 'ready', or 'error: ...' (the game then uses its Python AI)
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
    // For tests and debugging: how many searches were asked for / answered, and the last answer
    stats: function () { return JSON.stringify({ status: state.status, requests: state.requests, answers: state.answers, last: state.last }); },
  };
})();
