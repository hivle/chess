// Browser version: the same engine (chess.cc, posn.cc) compiled to WebAssembly.
// These few functions are all the page (web/index.html) needs; it does the drawing
// and the clicking in JavaScript. Build with `make web` (needs Emscripten).
#include <emscripten/emscripten.h>
#include <vector>
#include "chess.h"
#include "posn.h"

namespace {
Board game;
std::vector<int> moves;  // legal moves of the last chess_moves() call
}

extern "C" {

EMSCRIPTEN_KEEPALIVE void chess_reset() { game = Board(); }

// The piece letter on a square (K Q R B N P, lowercase = Black), or 32 (a space) if empty.
EMSCRIPTEN_KEEPALIVE int chess_piece(int row, int col) { return game.pieceAt(row, col); }

EMSCRIPTEN_KEEPALIVE int chess_white_to_move() { return game.sideToMove() == Color::White; }

// 0 = still playing, 1 = White wins, 2 = Black wins, 3 = draw
EMSCRIPTEN_KEEPALIVE int chess_result() { return static_cast<int>(game.result()); }

EMSCRIPTEN_KEEPALIVE int chess_in_check() { return game.inCheck(game.sideToMove()); }

// Square of the king of the side to move, as row * 8 + col.
EMSCRIPTEN_KEEPALIVE int chess_king() {
    posn k = game.locateKing(game.sideToMove());
    return k.getRow() * 8 + k.getCol();
}

// Works out the legal moves of the piece on a square and returns how many there are.
// Read them one by one with chess_move_at().
EMSCRIPTEN_KEEPALIVE int chess_moves(int row, int col) {
    std::vector<posn> quiet, captures;
    game.legalMoves(posn(row, col), quiet, captures);
    moves.clear();
    for (const posn& p : quiet) moves.push_back(p.getRow() * 8 + p.getCol());
    for (const posn& p : captures) moves.push_back(64 + p.getRow() * 8 + p.getCol());
    return static_cast<int>(moves.size());
}

// Destination square (row * 8 + col), plus 64 if the move captures a piece.
EMSCRIPTEN_KEEPALIVE int chess_move_at(int i) {
    return i >= 0 && i < static_cast<int>(moves.size()) ? moves[i] : -1;
}

// promotion: the letter 'q', 'r', 'b' or 'n'. Returns 1 if the move was played.
EMSCRIPTEN_KEEPALIVE int chess_move(int from, int to, int promotion) {
    return game.move(posn(from / 8, from % 8), posn(to / 8, to % 8), static_cast<char>(promotion));
}

EMSCRIPTEN_KEEPALIVE int chess_undo() { return game.revert(); }

}
