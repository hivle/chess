// The opening book: common openings the AI can play from memory instead of
// working them out. The lines are written in openings.txt and reach the engine
// through book_data.h (see make_book.py).
#ifndef CHESS_BOOK_H
#define CHESS_BOOK_H

#include <cstdint>
#include <string>
#include <vector>
#include "../engine/chess.h"

namespace book {

// A book move for the position, if it is in the book. Positions are recognised
// however they were reached. `seed` picks among the moves the book knows there
// (the same seed gives the same move). Returns how many it knew; 0 = not in the book.
int pick(const Board& board, unsigned seed, int& from, int& to);

// The name of the opening a game has followed: that of the last of its positions
// (given as ai::positionKey values, in order) where a book line ends. "" if none.
std::string name(const std::vector<std::uint64_t>& gameKeys);

// How many lines of the book were loaded (every move in them legal).
int lines();

}  // namespace book

#endif
