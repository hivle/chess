// C interface to the chess engine in ../engine, so other languages can use it:
// Python loads it with ctypes (see engine_native.py), the web build calls it from JavaScript.
//
// Squares are numbers 0..63 = row * 8 + col, with row 0 = rank 8 and col 0 = file a
// (the same layout as the engine's posn(row, col)), so a8 = 0, h8 = 7, a1 = 56, h1 = 63.
#ifndef CHESS_CAPI_H
#define CHESS_CAPI_H

#if defined(_WIN32)
#  define CE_API __declspec(dllexport)
#elif defined(__EMSCRIPTEN__)
#  include <emscripten/emscripten.h>
#  define CE_API EMSCRIPTEN_KEEPALIVE
#else
#  define CE_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

// Changes whenever a function or struct below changes; the Python loader checks it.
#define CE_ABI_VERSION 2

typedef struct ce_game ce_game;  // one game: an engine Board plus what the search needs

CE_API int ce_abi_version(void);

CE_API ce_game* ce_new(void);  // standard starting position
CE_API void ce_free(ce_game* g);

// --- Rules (straight from the engine's Board) ---

// Set up a position from FEN. Returns 1, or 0 if the text isn't a valid position
// (the game is then unchanged). Forgets earlier moves.
CE_API int ce_set_fen(ce_game* g, const char* fen);
// Writes the position as FEN (with a terminating 0) into out. Returns its length,
// or -1 if `capacity` is too small.
CE_API int ce_get_fen(const ce_game* g, char* out, int capacity);
// The 64 squares as letters (uppercase = White, ' ' = empty), a8 first. No terminating 0.
CE_API void ce_board(const ce_game* g, char* out64);
CE_API int ce_white_to_move(const ce_game* g);

// Legal destinations of the piece on `from`, if it belongs to the side to move.
// quiet / captures each need room for 32 squares. Returns quietCount + 256 * captureCount.
CE_API int ce_legal_from(const ce_game* g, int from, int* quiet, int* captures);
// Every legal move of the side to move as from * 64 + to (a promotion counts once).
// Writes at most `capacity` of them; returns how many there are.
CE_API int ce_legal_all(const ce_game* g, int* moves, int capacity);
CE_API int ce_has_legal_move(const ce_game* g);
CE_API int ce_in_check(const ce_game* g, int white);

// Plays a legal move. promotion is 'q', 'r', 'b' or 'n' (used only when a pawn
// reaches the last rank). Returns 0 and changes nothing if the move isn't legal
// or the game is over.
CE_API int ce_move(ce_game* g, int from, int to, int promotion);
CE_API int ce_revert(ce_game* g);  // undo the last move; 0 if there is none

enum { CE_IN_PROGRESS = 0, CE_WHITE_WINS = 1, CE_BLACK_WINS = 2, CE_DRAW = 3 };
CE_API int ce_result(const ce_game* g);

// Counts every legal move sequence `depth` moves long (the engine's own perft).
CE_API long long ce_perft(ce_game* g, int depth);

// --- AI (native/search.cc) ---

// Score of the position in centipawns from White's side (100 = one pawn):
// material, piece placement, pawn structure and king safety.
CE_API int ce_eval(const ce_game* g);

typedef struct {
    int max_depth;     // stop after this many plies of iterative deepening (1..64)
    int time_ms;       // and stop when this much time is used; 0 = no time limit
    long long max_nodes;  // and after this many positions; 0 = no limit
    int tie_margin;    // root moves within this many centipawns of the best count as equal
    unsigned seed;     // picks among equal moves; the same seed gives the same move
    int use_book;      // 1 = in a known opening, play a move from the book (native/book.h) without searching
} ce_limits;

typedef struct {
    int from, to;      // the chosen move, or -1 if the side to move has none
    int promotion;     // 'q', 'r', 'b', 'n', or 0 when the move isn't a promotion
    int score;         // centipawns from White's side; beyond +-90000 means forced mate
    int depth;         // deepest search that finished; 0 = the move came from the opening book
    long long nodes;   // positions searched
    int time_ms;       // time used
    int equal_moves;   // how many root moves were within tie_margin of the best
} ce_search_result;

// Searches the current position (the game's earlier moves count for repetition
// draws). The game itself is not changed. Returns 1 if a move was found.
CE_API int ce_search(ce_game* g, const ce_limits* limits, ce_search_result* out);
// The name of the opening this game has followed, e.g. "Sicilian Defence, Najdorf"
// (with a terminating 0). Returns its length; 0 if the game isn't a known opening,
// -1 if `capacity` is too small.
CE_API int ce_opening_name(const ce_game* g, char* out, int capacity);
// How many opening lines the book holds.
CE_API int ce_book_lines(void);

// Makes a running ce_search on this game return as soon as it can (call from another thread).
CE_API void ce_stop(ce_game* g);

#ifdef __cplusplus
}
#endif
#endif
