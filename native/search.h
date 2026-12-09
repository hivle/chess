// The AI: position evaluation and an alpha-beta search, built on the engine's
// fast interface (pseudoMoves / tryMove / passMove / revert).
#ifndef CHESS_SEARCH_H
#define CHESS_SEARCH_H

#include <atomic>
#include <cstdint>
#include <string>
#include <vector>
#include "../engine/chess.h"
#include "chess_capi.h"

namespace ai {

// A number that identifies the position (pieces, side to move, castling and en passant rights).
std::uint64_t positionKey(const Board& board);

// Centipawns from White's side. Same terms and numbers as ai.py's _fast_evaluate.
int evaluate(const Board& board);

// gameKeys: positionKey of every earlier position of the game (for repetition draws).
void search(const Board& root, const std::vector<std::uint64_t>& gameKeys,
            const ce_limits& limits, const std::atomic<bool>& stop, ce_search_result& out);

}  // namespace ai

#endif
