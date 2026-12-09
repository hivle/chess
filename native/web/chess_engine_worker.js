// Web Worker: runs the C++ chess engine (compiled to WebAssembly by
// build_web.py -> chess_engine.js / chess_engine.wasm) off the page's main
// thread, so the game keeps drawing while the AI thinks.
//
// Messages in:  {id, moves: [[from, to, 'q'], ...], fen, limits: {max_depth, time_ms, tie_margin, seed, max_nodes}}
//   moves is the game so far from the normal starting position (so the engine
//   knows the earlier positions and sees repetition draws); fen is the current
//   position, used to check the replay and on its own if there are no moves.
// Messages out: {ready: true} once loaded, {ready: false, error} if loading failed,
//   then per request {id, ok: true, from, to, promotion, score, depth, nodes, time_ms, equal_moves}
//   or {id, ok: false, error}.
'use strict';

let engine = null;        // the Emscripten module
const waiting = [];       // requests that arrived before the engine finished loading

function setFen(game, fen) {
  const size = engine.lengthBytesUTF8(fen) + 1;
  const text = engine._malloc(size);
  engine.stringToUTF8(fen, text, size);
  const ok = engine._ce_set_fen(game, text);
  engine._free(text);
  return ok;
}

function getFen(game) {
  const text = engine._malloc(128);
  const length = engine._ce_get_fen(game, text, 128);
  const fen = length >= 0 ? engine.UTF8ToString(text) : '';
  engine._free(text);
  return fen;
}

function search(request) {
  const game = engine._ce_new();
  try {
    // Replay the game so the engine has its history; fall back to the bare position
    let replayed = (request.moves || []).length > 0;
    for (const [from, to, promotion] of request.moves || []) {
      if (!engine._ce_move(game, from, to, (promotion || 'q').toLowerCase().charCodeAt(0))) {
        replayed = false;
        break;
      }
    }
    const wanted = (request.fen || '').split(' ');
    const got = getFen(game).split(' ');
    if (request.fen && (!replayed || got[0] !== wanted[0] || got[1] !== wanted[1])) {
      if (!setFen(game, request.fen)) return { ok: false, error: 'the engine cannot load this position' };
    }

    // struct ce_limits { int max_depth; int time_ms; long long max_nodes; int tie_margin; unsigned seed; }
    const limits = engine._malloc(24);
    const L = request.limits || {};
    engine.HEAP32[limits >> 2] = L.max_depth || 64;
    engine.HEAP32[(limits + 4) >> 2] = L.time_ms || 0;
    engine.HEAP32[(limits + 8) >> 2] = L.max_nodes || 0;   // low half of the 64-bit count
    engine.HEAP32[(limits + 12) >> 2] = 0;
    engine.HEAP32[(limits + 16) >> 2] = L.tie_margin || 0;
    engine.HEAPU32[(limits + 20) >> 2] = (L.seed || 0) >>> 0;
    // struct ce_search_result { int from, to, promotion, score, depth; long long nodes; int time_ms, equal_moves; }
    const out = engine._malloc(40);
    engine._ce_search(game, limits, out);
    const int = (offset) => engine.HEAP32[(out + offset) >> 2];
    const result = {
      ok: true, from: int(0), to: int(4),
      promotion: int(8) ? String.fromCharCode(int(8)) : '',
      score: int(12), depth: int(16),
      nodes: engine.HEAPU32[(out + 24) >> 2] + engine.HEAP32[(out + 28) >> 2] * 4294967296,
      time_ms: int(32), equal_moves: int(36),
    };
    engine._free(limits);
    engine._free(out);
    return result;
  } finally {
    engine._ce_free(game);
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
  importScripts('chess_engine.js');   // defines createChessEngine (Emscripten's loader)
  createChessEngine().then((module) => {
    if (module._ce_abi_version() !== 1) throw new Error('engine version mismatch');
    engine = module;
    self.postMessage({ ready: true });
    while (waiting.length) answer(waiting.shift());
  }).catch((error) => self.postMessage({ ready: false, error: String(error) }));
} catch (error) {
  self.postMessage({ ready: false, error: String(error) });
}
