// A plain JavaScript interface to the C++ chess engine (compiled to
// WebAssembly by build_web.py). Used in three places: the engine's Web Worker
// (AI searches), the pygame web version's page (rules, see engine_web.py) and
// the lite JavaScript version (lite/chess.js).
//
//   const api = chessEngineApi(await createChessEngine());
//   const game = api.create();            // starting position
//   api.move(game, 52, 36, 'q');          // e2e4
//   api.legalFrom(game, 12);              // {quiet: [...], captures: [...]}
//
// Squares are numbers 0..63 = row * 8 + col with a8 = 0 and h1 = 63, as in
// native/chess_capi.h, which documents every function wrapped here.
'use strict';

function chessEngineApi(m) {
  if (m._ce_abi_version() !== 2) throw new Error('engine version mismatch');
  // Scratch memory shared by every call (the engine never keeps these pointers)
  const bufA = m._malloc(4 * 256);
  const bufB = m._malloc(4 * 256);
  const ints = (pointer, count) => Array.from(m.HEAP32.subarray(pointer >> 2, (pointer >> 2) + count));

  const api = {
    module: m,
    create: () => m._ce_new(),
    free: (game) => m._ce_free(game),

    setFen(game, fen) {
      const size = m.lengthBytesUTF8(fen) + 1;
      const text = m._malloc(size);
      m.stringToUTF8(fen, text, size);
      const ok = m._ce_set_fen(game, text);
      m._free(text);
      return ok === 1;
    },
    fen(game) {
      return m._ce_get_fen(game, bufA, 256) >= 0 ? m.UTF8ToString(bufA) : '';
    },
    // The 64 squares as one string, a8 first: letters, uppercase = White, ' ' = empty
    board(game) {
      m._ce_board(game, bufA);
      return m.UTF8ToString(bufA, 64);
    },
    whiteToMove: (game) => m._ce_white_to_move(game) === 1,

    legalFrom(game, from) {
      const n = m._ce_legal_from(game, from, bufA, bufB);
      return { quiet: ints(bufA, n % 256), captures: ints(bufB, n >> 8) };
    },
    // Every legal move as [from, to]
    legalAll(game) {
      const n = Math.min(m._ce_legal_all(game, bufA, 256), 256);
      return ints(bufA, n).map((move) => [move >> 6, move & 63]);
    },
    hasLegalMove: (game) => m._ce_has_legal_move(game) === 1,
    inCheck: (game, white) => m._ce_in_check(game, white ? 1 : 0) === 1,

    // promotion: 'q', 'r', 'b' or 'n' (only used when a pawn reaches the last rank)
    move: (game, from, to, promotion) =>
      m._ce_move(game, from, to, (promotion || 'q').toLowerCase().charCodeAt(0)) === 1,
    revert: (game) => m._ce_revert(game) === 1,
    // 0 = in progress, 1 = White wins, 2 = Black wins, 3 = draw
    result: (game) => m._ce_result(game),
    perft: (game, depth) => Number(m._ce_perft(game, depth)),
    evaluate: (game) => m._ce_eval(game),
    // The name of the opening the game has followed ('' if none)
    opening: (game) => (m._ce_opening_name(game, bufA, 256) > 0 ? m.UTF8ToString(bufA) : ''),
    bookLines: () => m._ce_book_lines(),

    // limits: {max_depth, time_ms, max_nodes, tie_margin, seed, use_book}, all optional.
    // use_book: in a known opening, answer at once from the opening book (depth 0).
    // Returns {from, to, promotion, score, depth, nodes, time_ms, equal_moves};
    // from is -1 when the side to move has no move.
    search(game, limits) {
      const L = limits || {};
      // struct ce_limits { int max_depth; int time_ms; long long max_nodes; int tie_margin; unsigned seed; int use_book; }
      const input = bufA;
      m.HEAP32[input >> 2] = L.max_depth || 64;
      m.HEAP32[(input + 4) >> 2] = L.time_ms || 0;
      m.HEAP32[(input + 8) >> 2] = L.max_nodes || 0;   // low half of the 64-bit count
      m.HEAP32[(input + 12) >> 2] = 0;
      m.HEAP32[(input + 16) >> 2] = L.tie_margin || 0;
      m.HEAPU32[(input + 20) >> 2] = (L.seed || 0) >>> 0;
      m.HEAP32[(input + 24) >> 2] = L.use_book ? 1 : 0;
      // struct ce_search_result { int from, to, promotion, score, depth; long long nodes; int time_ms, equal_moves; }
      const out = bufB;
      m._ce_search(game, input, out);
      const int = (offset) => m.HEAP32[(out + offset) >> 2];
      return {
        from: int(0), to: int(4),
        promotion: int(8) ? String.fromCharCode(int(8)) : '',
        score: int(12), depth: int(16),
        nodes: m.HEAPU32[(out + 24) >> 2] + m.HEAP32[(out + 28) >> 2] * 4294967296,
        time_ms: int(32), equal_moves: int(36),
      };
    },

    // Bring `game` to the position after `moves` ([[from, to, 'q'], ...] from
    // the normal starting position), so the engine knows the earlier positions
    // and sees repetition draws. If the moves don't lead to `fen` (or there are
    // none), the bare position is loaded instead. Returns false if neither works.
    replay(game, moves, fen) {
      api.setFen(game, 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1');
      let replayed = (moves || []).length > 0;
      for (const [from, to, promotion] of moves || []) {
        if (!api.move(game, from, to, promotion)) { replayed = false; break; }
      }
      if (!fen) return true;
      const wanted = fen.split(' ');
      const got = api.fen(game).split(' ');
      if (replayed && got[0] === wanted[0] && got[1] === wanted[1]) return true;
      return api.setFen(game, fen);
    },
  };
  return api;
}

if (typeof module !== 'undefined' && module.exports) module.exports = chessEngineApi;
