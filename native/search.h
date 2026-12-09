// The AI: position evaluation and an alpha-beta search, built on the engine's
// public Board interface (legalMoves / move / revert / result / inCheck).
#ifndef CHESS_SEARCH_H
#define CHESS_SEARCH_H

#include <atomic>
#include <cstdint>
#include <string>
#include <vector>
#include "../engine/chess.h"
#include "chess_capi.h"

namespace ai {

// The parts of a position the Board doesn't let us read directly. The search keeps
// its own copy so it can tell positions apart (hashing) without building a FEN string.
struct Meta {
    std::uint8_t castle = 0;   // bit 0 = White kingside, 1 = White queenside, 2 = Black kingside, 3 = Black queenside
    std::int8_t epFile = -1;   // file of the en passant square, or -1
    std::int16_t halfmove = 0; // half-moves since the last capture or pawn move
};

Meta metaFromFEN(const std::string& fen);
// Meta of the position reached by playing from -> to (call BEFORE making the move on the board).
Meta metaAfter(const Board& before, Meta meta, int from, int to);
// A number that identifies the position (pieces, side to move, castling and en passant rights).
std::uint64_t positionKey(const Board& board, const Meta& meta);

// Centipawns from White's side. Same terms and numbers as ai.py's _fast_evaluate.
int evaluate(const Board& board);

// gameKeys: positionKey of every earlier position of the game (for repetition draws).
void search(const Board& root, const Meta& rootMeta, const std::vector<std::uint64_t>& gameKeys,
            const ce_limits& limits, const std::atomic<bool>& stop, ce_search_result& out);

}  // namespace ai

#endif
