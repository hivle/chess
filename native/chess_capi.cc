#include "chess_capi.h"

#include <atomic>
#include <cstring>
#include <string>
#include <vector>

#include "../engine/chess.h"
#include "book.h"
#include "search.h"

// One game. The engine's Board does the rules; `keys` remembers every position
// so far, so the search can recognise repeated positions.
struct ce_game {
    Board board;
    std::vector<std::uint64_t> keys;     // a key per position so far; the last one is the current position
    std::atomic<bool> stop{false};

    ce_game() { resetShadow(); }
    void resetShadow() { keys.assign(1, ai::positionKey(board)); }
};

namespace {

bool onBoard(int square) { return square >= 0 && square < 64; }
posn toPosn(int square) { return posn(square / 8, square % 8); }
int toIndex(const posn& p) { return p.getRow() * 8 + p.getCol(); }

}  // namespace

// Nothing below lets a C++ exception escape: a caller in another language couldn't handle it.
extern "C" {

int ce_abi_version(void) { return CE_ABI_VERSION; }

ce_game* ce_new(void) {
    try { return new ce_game(); } catch (...) { return nullptr; }
}

void ce_free(ce_game* g) { delete g; }

int ce_set_fen(ce_game* g, const char* fen) {
    if (!g || !fen) return 0;
    try {
        if (!g->board.loadFEN(fen)) return 0;
        g->resetShadow();
        return 1;
    } catch (...) { return 0; }
}

int ce_get_fen(const ce_game* g, char* out, int capacity) {
    if (!g || !out) return -1;
    try {
        std::string fen = g->board.toFEN();
        if (static_cast<int>(fen.size()) + 1 > capacity) return -1;
        std::memcpy(out, fen.c_str(), fen.size() + 1);
        return static_cast<int>(fen.size());
    } catch (...) { return -1; }
}

void ce_board(const ce_game* g, char* out64) {
    if (!g || !out64) return;
    for (int i = 0; i < 64; i++) out64[i] = g->board.pieceAt(i / 8, i % 8);
}

int ce_white_to_move(const ce_game* g) { return g && g->board.sideToMove() == Color::White; }

int ce_legal_from(const ce_game* g, int from, int* quiet, int* captures) {
    if (!g || !onBoard(from)) return 0;
    try {
        std::vector<posn> q, c;
        g->board.legalMoves(toPosn(from), q, c);
        for (std::size_t i = 0; i < q.size() && i < 32; i++) if (quiet) quiet[i] = toIndex(q[i]);
        for (std::size_t i = 0; i < c.size() && i < 32; i++) if (captures) captures[i] = toIndex(c[i]);
        return static_cast<int>(std::min<std::size_t>(q.size(), 32) + 256 * std::min<std::size_t>(c.size(), 32));
    } catch (...) { return 0; }
}

int ce_legal_all(const ce_game* g, int* moves, int capacity) {
    if (!g) return 0;
    try {
        int count = 0;
        std::vector<posn> q, c;
        for (int from = 0; from < 64; from++) {
            q.clear();
            c.clear();
            g->board.legalMoves(toPosn(from), q, c);
            q.insert(q.end(), c.begin(), c.end());
            for (const posn& to : q) {
                if (moves && count < capacity) moves[count] = from * 64 + toIndex(to);
                count++;
            }
        }
        return count;
    } catch (...) { return 0; }
}

int ce_has_legal_move(const ce_game* g) {
    if (!g) return 0;
    try {
        std::vector<posn> q, c;
        for (int from = 0; from < 64; from++) {
            g->board.legalMoves(toPosn(from), q, c);
            if (!q.empty() || !c.empty()) return 1;
        }
        return 0;
    } catch (...) { return 0; }
}

int ce_in_check(const ce_game* g, int white) {
    if (!g) return 0;
    try { return g->board.inCheck(white ? Color::White : Color::Black); } catch (...) { return 0; }
}

int ce_move(ce_game* g, int from, int to, int promotion) {
    if (!g || !onBoard(from) || !onBoard(to)) return 0;
    try {
        char promo = promotion ? static_cast<char>(promotion) : 'q';
        if (!g->board.move(toPosn(from), toPosn(to), promo)) return 0;
        g->keys.push_back(ai::positionKey(g->board));
        return 1;
    } catch (...) { return 0; }
}

int ce_revert(ce_game* g) {
    if (!g || g->keys.size() < 2) return 0;
    try {
        if (!g->board.revert()) return 0;
        g->keys.pop_back();
        return 1;
    } catch (...) { return 0; }
}

int ce_result(const ce_game* g) {
    if (!g) return CE_IN_PROGRESS;
    switch (g->board.result()) {
        case GameResult::WhiteWins: return CE_WHITE_WINS;
        case GameResult::BlackWins: return CE_BLACK_WINS;
        case GameResult::Draw: return CE_DRAW;
        default: return CE_IN_PROGRESS;
    }
}

long long ce_perft(ce_game* g, int depth) {
    if (!g) return 0;
    try { return g->board.perft(depth); } catch (...) { return 0; }
}

int ce_eval(const ce_game* g) {
    if (!g) return 0;
    try { return ai::evaluate(g->board); } catch (...) { return 0; }
}

int ce_search(ce_game* g, const ce_limits* limits, ce_search_result* out) {
    if (!g || !limits || !out) return 0;
    try {
        g->stop.store(false);
        if (limits->use_book) {
            int from = -1, to = -1;
            int known = book::pick(g->board, limits->seed, from, to);
            if (known > 0) {
                *out = ce_search_result{};
                out->from = from;
                out->to = to;
                out->equal_moves = known;
                return 1;
            }
        }
        // Search a fresh board set up from the current position. The engine checks
        // threefold repetition against its whole move history on every move, which
        // would slow a long game's search; the search gets the earlier positions as
        // keys instead and treats any repeat as a draw.
        Board root;
        if (!root.loadFEN(g->board.toFEN())) root = g->board;
        std::vector<std::uint64_t> earlier(g->keys.begin(), g->keys.end() - 1);
        ai::search(root, earlier, *limits, g->stop, *out);
        return out->from >= 0;
    } catch (...) {
        out->from = out->to = -1;
        return 0;
    }
}

int ce_opening_name(const ce_game* g, char* out, int capacity) {
    if (!g || !out || capacity < 1) return -1;
    try {
        std::string name = book::name(g->keys);
        if (static_cast<int>(name.size()) + 1 > capacity) return -1;
        std::memcpy(out, name.c_str(), name.size() + 1);
        return static_cast<int>(name.size());
    } catch (...) { out[0] = 0; return 0; }
}

int ce_book_lines(void) {
    try { return book::lines(); } catch (...) { return 0; }
}

void ce_stop(ce_game* g) {
    if (g) g->stop.store(true);
}

}  // extern "C"
