#include "book.h"

#include <algorithm>
#include <sstream>
#include <unordered_map>
#include <utility>

#include "book_data.h"
#include "search.h"

namespace book {
namespace {

struct Entry {
    std::vector<std::pair<int, int>> moves;  // (from, to) as row * 8 + col, in the order first seen
    std::string name;                        // set where a line ends
};

struct Table {
    std::unordered_map<std::uint64_t, Entry> positions;
    int lines = 0;

    Table() {
        for (const BookLine& line : BOOK_LINES) {
            Board board;
            std::istringstream moves(line.moves);
            std::string move;
            bool ok = true;
            // Play the line through, remembering each move under the position it was played from
            std::vector<std::pair<std::uint64_t, std::pair<int, int>>> steps;
            while (ok && moves >> move) {
                ok = move.size() == 4;
                if (!ok) break;
                try {
                    posn from(move.substr(0, 2)), to(move.substr(2, 2));
                    std::uint64_t key = ai::positionKey(board);
                    ok = board.move(from, to);
                    if (ok) steps.push_back({key, {from.getRow() * 8 + from.getCol(), to.getRow() * 8 + to.getCol()}});
                } catch (...) {
                    ok = false;
                }
            }
            if (!ok) continue;  // a bad line is left out whole (make_book.py and the tests catch it)
            for (const auto& step : steps) {
                auto& known = positions[step.first].moves;
                if (std::find(known.begin(), known.end(), step.second) == known.end()) known.push_back(step.second);
            }
            Entry& last = positions[ai::positionKey(board)];
            if (last.name.empty()) last.name = line.name;
            lines++;
        }
    }
};

const Table& table() {
    static const Table instance;  // built on first use
    return instance;
}

}  // namespace

int pick(const Board& board, unsigned seed, int& from, int& to) {
    const auto& positions = table().positions;
    auto found = positions.find(ai::positionKey(board));
    if (found == positions.end() || found->second.moves.empty()) return 0;
    // Keep only moves that are legal here (two different positions could share a key)
    std::vector<std::pair<int, int>> playable;
    std::vector<posn> quiet, captures;
    for (const auto& move : found->second.moves) {
        posn start(move.first / 8, move.first % 8), end(move.second / 8, move.second % 8);
        board.legalMoves(start, quiet, captures);
        if (std::find(quiet.begin(), quiet.end(), end) != quiet.end() ||
            std::find(captures.begin(), captures.end(), end) != captures.end())
            playable.push_back(move);
    }
    if (playable.empty()) return 0;
    const auto& choice = playable[seed % playable.size()];
    from = choice.first;
    to = choice.second;
    return static_cast<int>(playable.size());
}

std::string name(const std::vector<std::uint64_t>& gameKeys) {
    const auto& positions = table().positions;
    for (auto key = gameKeys.rbegin(); key != gameKeys.rend(); ++key) {
        auto found = positions.find(*key);
        if (found != positions.end() && !found->second.name.empty()) return found->second.name;
    }
    return "";
}

int lines() { return table().lines; }

}  // namespace book
