// Web Worker: runs the C++ chess engine (compiled to WebAssembly by
// build_web.py -> chess_engine.js / chess_engine.wasm) off the page's main
// thread, so the game keeps drawing while the AI thinks.
//
// Messages in:  {id, moves: [[from, to, 'q'], ...], fen, limits: {max_depth, time_ms, tie_margin, seed, max_nodes, use_book}}
//   moves is the game so far from the normal starting position (so the engine
//   knows the earlier positions and sees repetition draws); fen is the current
//   position, used to check the replay and on its own if there are no moves.
// Messages out: {ready: true} once loaded, {ready: false, error} if loading failed,
//   then per request {id, ok: true, from, to, promotion, score, depth, nodes, time_ms, equal_moves}
//   or {id, ok: false, error}.
'use strict';

let engine = null;        // the engine's JavaScript interface (chess_engine_api.js)
const waiting = [];       // requests that arrived before the engine finished loading

function search(request) {
  const game = engine.create();
  try {
    if (!engine.replay(game, request.moves, request.fen)) {
      return { ok: false, error: 'the engine cannot load this position' };
    }
    const result = engine.search(game, request.limits);
    result.ok = true;
    return result;
  } finally {
    engine.free(game);
  }
}

function answer(request) {
  let reply;
  try {
    reply = search(request);
  } catch (error) {
    reply = { ok: false, error: String(error) };
  }
  reply.id = request.id;
  self.postMessage(reply);
}

self.onmessage = (event) => {
  if (engine) answer(event.data);
  else waiting.push(event.data);
};

try {
  importScripts('chess_engine_dc2c980.js');       // defines createChessEngine (Emscripten's loader)
  importScripts('chess_engine_api_dc2c980.js');   // defines chessEngineApi
  createChessEngine().then((module) => {
    engine = chessEngineApi(module);
    self.postMessage({ ready: true });
    while (waiting.length) answer(waiting.shift());
  }).catch((error) => self.postMessage({ ready: false, error: String(error) }));
} catch (error) {
  self.postMessage({ ready: false, error: String(error) });
}
