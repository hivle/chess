#include "search.h"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <cstring>

namespace ai {
namespace {

const char EMPTY = ' ';
const int INF = 1000000;
const int MATE = 100000;        // a mate found `ply` moves from the root scores MATE - ply
const int MATE_BOUND = 99000;   // anything beyond this is a mate score
const int MAX_PLY = 96;

bool isWhite(char p) { return p >= 'A' && p <= 'Z'; }
char upper(char p) { return (p >= 'a' && p <= 'z') ? static_cast<char>(p - 32) : p; }
posn sq(int index) { return posn(index / 8, index % 8); }

// ---------------------------------------------------------------- evaluation
// Ported from ai.py so both AIs judge a position identically (tests check this).
// Tables are from White's side, first row = rank 8; Black reads them mirrored.

const int PST_P[64] = {
       0,    0,    0,    0,    0,    0,    0,    0,
      50,   50,   50,   50,   50,   50,   50,   50,
      10,   10,   20,   30,   30,   20,   10,   10,
       5,    5,   10,   25,   25,   10,    5,    5,
       0,    0,    0,   20,   20,    0,    0,    0,
       5,   -5,  -10,    0,    0,  -10,   -5,    5,
       5,   10,   10,  -20,  -20,   10,   10,    5,
       0,    0,    0,    0,    0,    0,    0,    0
};

const int PST_N[64] = {
     -50,  -40,  -30,  -30,  -30,  -30,  -40,  -50,
     -40,  -20,    0,    0,    0,    0,  -20,  -40,
     -30,    0,   10,   15,   15,   10,    0,  -30,
     -30,    5,   15,   20,   20,   15,    5,  -30,
     -30,    0,   15,   20,   20,   15,    0,  -30,
     -30,    5,   10,   15,   15,   10,    5,  -30,
     -40,  -20,    0,    5,    5,    0,  -20,  -40,
     -50,  -40,  -30,  -30,  -30,  -30,  -40,  -50
};

const int PST_B[64] = {
     -20,  -10,  -10,  -10,  -10,  -10,  -10,  -20,
     -10,    0,    0,    0,    0,    0,    0,  -10,
     -10,    0,    5,   10,   10,    5,    0,  -10,
     -10,    5,    5,   10,   10,    5,    5,  -10,
     -10,    0,   10,   10,   10,   10,    0,  -10,
     -10,   10,   10,   10,   10,   10,   10,  -10,
     -10,    5,    0,    0,    0,    0,    5,  -10,
     -20,  -10,  -10,  -10,  -10,  -10,  -10,  -20
};

const int PST_R[64] = {
       0,    0,    0,    0,    0,    0,    0,    0,
       5,   10,   10,   10,   10,   10,   10,    5,
      -5,    0,    0,    0,    0,    0,    0,   -5,
      -5,    0,    0,    0,    0,    0,    0,   -5,
      -5,    0,    0,    0,    0,    0,    0,   -5,
      -5,    0,    0,    0,    0,    0,    0,   -5,
      -5,    0,    0,    0,    0,    0,    0,   -5,
       0,    0,    0,    5,    5,    0,    0,    0
};

const int PST_Q[64] = {
     -20,  -10,  -10,   -5,   -5,  -10,  -10,  -20,
     -10,    0,    0,    0,    0,    0,    0,  -10,
     -10,    0,    5,    5,    5,    5,    0,  -10,
      -5,    0,    5,    5,    5,    5,    0,   -5,
       0,    0,    5,    5,    5,    5,    0,   -5,
     -10,    5,    5,    5,    5,    5,    0,  -10,
     -10,    0,    5,    0,    0,    0,    0,  -10,
     -20,  -10,  -10,   -5,   -5,  -10,  -10,  -20
};

const int PST_K[64] = {
     -30,  -40,  -40,  -50,  -50,  -40,  -40,  -30,
     -30,  -40,  -40,  -50,  -50,  -40,  -40,  -30,
     -30,  -40,  -40,  -50,  -50,  -40,  -40,  -30,
     -30,  -40,  -40,  -50,  -50,  -40,  -40,  -30,
     -20,  -30,  -30,  -40,  -40,  -30,  -30,  -20,
     -10,  -20,  -20,  -20,  -20,  -20,  -20,  -10,
      20,   20,    0,    0,    0,    0,   20,   20,
      20,   30,   10,    0,    0,   10,   30,   20
};

const int KING_END[64] = {
     -50,  -40,  -30,  -20,  -20,  -30,  -40,  -50,
     -30,  -20,  -10,    0,    0,  -10,  -20,  -30,
     -30,  -10,   20,   30,   30,   20,  -10,  -30,
     -30,  -10,   30,   40,   40,   30,  -10,  -30,
     -30,  -10,   30,   40,   40,   30,  -10,  -30,
     -30,  -10,   20,   30,   30,   20,  -10,  -30,
     -30,  -30,    0,    0,    0,    0,  -30,  -30,
     -50,  -30,  -30,  -30,  -30,  -30,  -30,  -50
};


const int ENDGAME_MATERIAL = 2600;  // endgame once the pieces (not pawns/kings) are worth this or less
const int DOUBLED_PAWN = -15;
const int ISOLATED_PAWN = -12;
const int PASSED_PAWN[8] = {0, 5, 10, 20, 35, 60, 100, 0};  // by ranks advanced
const int KING_SHIELD = 10;

int pieceValue(char kind) {  // kind is an uppercase letter
    switch (kind) {
        case 'P': return 100;
        case 'N': return 320;
        case 'B': return 330;
        case 'R': return 500;
        case 'Q': return 900;
        default: return 0;
    }
}

const int* pieceTable(char kind) {
    switch (kind) {
        case 'P': return PST_P;
        case 'N': return PST_N;
        case 'B': return PST_B;
        case 'R': return PST_R;
        default: return PST_Q;
    }
}

struct PawnList {
    int row[8 * 8], col[8 * 8], count = 0;
    void add(int r, int c) { row[count] = r; col[count] = c; count++; }
};

// Doubled/isolated penalties and passed pawn bonuses for one side
int pawnStructure(const PawnList& own, const PawnList& enemy, bool white) {
    int files[8] = {0};
    for (int i = 0; i < own.count; i++) files[own.col[i]]++;
    int score = 0;
    for (int f = 0; f < 8; f++)
        if (files[f] > 1) score += DOUBLED_PAWN * (files[f] - 1);
    for (int i = 0; i < own.count; i++) {
        int r = own.row[i], c = own.col[i];
        if (!((c > 0 && files[c - 1]) || (c < 7 && files[c + 1]))) score += ISOLATED_PAWN;
        // Passed: no enemy pawn ahead on this or a neighbouring file
        bool passed = true;
        for (int j = 0; j < enemy.count && passed; j++) {
            bool ahead = white ? enemy.row[j] < r : enemy.row[j] > r;
            if (ahead && std::abs(enemy.col[j] - c) <= 1) passed = false;
        }
        if (passed) score += PASSED_PAWN[((white ? 6 - r : r - 1) + 8) % 8];
    }
    return score;
}

int shield(const Board& b, int kingCol, int nearRow, int farRow, char pawn) {
    int score = 0;
    for (int c = kingCol - 1; c <= kingCol + 1; c++) {
        if (c < 0 || c > 7) continue;
        if (b.pieceAt(nearRow, c) == pawn) score += KING_SHIELD;
        else if (b.pieceAt(farRow, c) == pawn) score += KING_SHIELD / 2;
    }
    return score;
}

}  // namespace

int evaluate(const Board& b) {
    int score = 0;
    int others = 0;          // pieces other than kings
    int pieceMaterial = 0;   // non-pawn, non-king material: tells middlegame from endgame
    PawnList whitePawns, blackPawns;
    int wkRow = -1, wkCol = -1, bkRow = -1, bkCol = -1;
    // For the dead-draw check: what the (at most two) non-king pieces are
    char otherKind[2] = {0, 0};
    int otherColour[2] = {0, 0};

    for (int r = 0; r < 8; r++) {
        for (int c = 0; c < 8; c++) {
            char piece = b.pieceAt(r, c);
            if (piece == EMPTY) continue;
            if (piece == 'K') { wkRow = r; wkCol = c; continue; }
            if (piece == 'k') { bkRow = r; bkCol = c; continue; }
            bool white = isWhite(piece);
            char kind = upper(piece);
            if (others < 2) { otherKind[others] = kind; otherColour[others] = (r + c) % 2; }
            others++;
            int place = pieceTable(kind)[(white ? r : 7 - r) * 8 + c];
            int value = pieceValue(kind) + place;
            score += white ? value : -value;
            if (kind == 'P') (white ? whitePawns : blackPawns).add(r, c);
            else pieceMaterial += pieceValue(kind);
        }
    }

    // Neither side can ever mate (K v K, K+N v K, K+B v K, two same-coloured bishops): a draw
    if (others == 0) return 0;
    if (others == 1 && (otherKind[0] == 'N' || otherKind[0] == 'B')) return 0;
    if (others == 2 && otherKind[0] == 'B' && otherKind[1] == 'B' && otherColour[0] == otherColour[1]) return 0;

    bool endgame = pieceMaterial <= ENDGAME_MATERIAL;
    const int* kingTable = endgame ? KING_END : PST_K;
    if (wkRow >= 0) score += kingTable[wkRow * 8 + wkCol];
    if (bkRow >= 0) score -= kingTable[(7 - bkRow) * 8 + bkCol];

    score += pawnStructure(whitePawns, blackPawns, true) - pawnStructure(blackPawns, whitePawns, false);

    // Pawns in front of a king still on its back rank (middlegame only)
    if (!endgame) {
        if (wkRow == 7) score += shield(b, wkCol, 6, 5, 'P');
        if (bkRow == 0) score -= shield(b, bkCol, 1, 2, 'p');
    }
    return score;
}

// ------------------------------------------------------------------- hashing

namespace {

struct Zobrist {
    std::uint64_t piece[12][64], blackToMove, castle[16], epFile[8];
    Zobrist() {
        std::uint64_t s = 0x9E3779B97F4A7C15ULL;  // fixed seed: the same numbers on every run
        auto next = [&]() {
            s += 0x9E3779B97F4A7C15ULL;
            std::uint64_t z = s;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
            return z ^ (z >> 31);
        };
        for (auto& p : piece) for (auto& v : p) v = next();
        blackToMove = next();
        for (auto& v : castle) v = next();
        for (auto& v : epFile) v = next();
    }
};
const Zobrist ZOBRIST;

int pieceIndex(char p) {  // 0..11, or -1 for an empty square
    switch (p) {
        case 'P': return 0; case 'N': return 1; case 'B': return 2;
        case 'R': return 3; case 'Q': return 4; case 'K': return 5;
        case 'p': return 6; case 'n': return 7; case 'b': return 8;
        case 'r': return 9; case 'q': return 10; case 'k': return 11;
        default: return -1;
    }
}

}  // namespace

std::uint64_t positionKey(const Board& b, const Meta& m) {
    std::uint64_t key = 0;
    for (int i = 0; i < 64; i++) {
        int p = pieceIndex(b.pieceAt(i / 8, i % 8));
        if (p >= 0) key ^= ZOBRIST.piece[p][i];
    }
    if (b.sideToMove() == Color::Black) key ^= ZOBRIST.blackToMove;
    key ^= ZOBRIST.castle[m.castle & 15];
    if (m.epFile >= 0) key ^= ZOBRIST.epFile[m.epFile];
    return key;
}

Meta metaFromFEN(const std::string& fen) {
    // Fields: pieces, side, castling, en passant, halfmove clock, move number
    std::vector<std::string> field;
    std::string cur;
    for (char ch : fen) {
        if (ch == ' ') { if (!cur.empty()) field.push_back(cur); cur.clear(); }
        else cur += ch;
    }
    if (!cur.empty()) field.push_back(cur);
    Meta m;
    if (field.size() > 2)
        for (char ch : field[2]) {
            if (ch == 'K') m.castle |= 1;
            if (ch == 'Q') m.castle |= 2;
            if (ch == 'k') m.castle |= 4;
            if (ch == 'q') m.castle |= 8;
        }
    if (field.size() > 3 && field[3].size() == 2 && field[3][0] >= 'a' && field[3][0] <= 'h')
        m.epFile = static_cast<std::int8_t>(field[3][0] - 'a');
    if (field.size() > 4) m.halfmove = static_cast<std::int16_t>(std::atoi(field[4].c_str()));
    return m;
}

Meta metaAfter(const Board& b, Meta m, int from, int to) {
    int fr = from / 8, fc = from % 8, tr = to / 8, tc = to % 8;
    char piece = b.pieceAt(fr, fc);
    char kind = upper(piece);
    bool capture = b.pieceAt(tr, tc) != EMPTY || (kind == 'P' && fc != tc);

    // Same rules as the engine: rights end when the king moves, or a rook leaves or is taken on its corner
    if (piece == 'K') m.castle &= static_cast<std::uint8_t>(~3);
    if (piece == 'k') m.castle &= static_cast<std::uint8_t>(~12);
    for (int s : {from, to}) {
        if (s == 63) m.castle &= static_cast<std::uint8_t>(~1);
        if (s == 56) m.castle &= static_cast<std::uint8_t>(~2);
        if (s == 7) m.castle &= static_cast<std::uint8_t>(~4);
        if (s == 0) m.castle &= static_cast<std::uint8_t>(~8);
    }
    // En passant is possible only right after a two-square push with an enemy pawn beside it
    m.epFile = -1;
    if (kind == 'P' && std::abs(tr - fr) == 2) {
        char enemyPawn = isWhite(piece) ? 'p' : 'P';
        for (int dc : {-1, 1}) {
            int c = tc + dc;
            if (c >= 0 && c < 8 && b.pieceAt(tr, c) == enemyPawn) m.epFile = static_cast<std::int8_t>(fc);
        }
    }
    m.halfmove = (kind == 'P' || capture) ? 0 : static_cast<std::int16_t>(m.halfmove + 1);
    return m;
}

// -------------------------------------------------------------------- search

namespace {

struct Move {
    std::int8_t from = -1, to = -1;
    char promo = 0;     // 'q', 'r', 'b', 'n' or 0
    char piece = 0;     // the piece that moves
    char victim = 0;    // the piece it takes (EMPTY for a quiet move)
    int order = 0;      // higher = try earlier
    bool sameAs(const Move& o) const { return from == o.from && to == o.to && promo == o.promo; }
    bool quiet() const { return victim == EMPTY && promo == 0; }
};

struct Position {
    Board board;
    Meta meta;
};

enum Bound : std::uint8_t { NONE = 0, EXACT = 1, LOWER = 2, UPPER = 3 };

struct Entry {
    std::uint64_t key = 0;
    std::int32_t score = 0;
    std::int8_t from = -1, to = -1;
    char promo = 0;
    std::int8_t depth = -1;
    std::uint8_t bound = NONE;
};

class Searcher {
public:
    Searcher(const ce_limits& lim, const std::atomic<bool>& stopFlag, const std::vector<std::uint64_t>& gameKeys)
        : limits(lim), stop(stopFlag), keys(gameKeys) {
        // A small table is plenty for shallow searches; 2^20 entries = 16 MB for the deep ones
        std::size_t size = (limits.time_ms == 0 && limits.max_depth <= 4) ? (1u << 16) : (1u << 20);
        table.assign(size, Entry());
        mask = size - 1;
        std::memset(history, 0, sizeof(history));
        start = std::chrono::steady_clock::now();
    }

    void run(const Board& rootBoard, const Meta& rootMeta, ce_search_result& out);

private:
    const ce_limits& limits;
    const std::atomic<bool>& stop;
    std::vector<std::uint64_t> keys;   // earlier game positions, then the current search path
    std::vector<Entry> table;
    std::size_t mask = 0;
    Move killers[MAX_PLY][2];
    int history[12][64];
    long long nodes = 0;
    bool aborted = false;
    std::chrono::steady_clock::time_point start;

    int elapsedMs() const {
        return static_cast<int>(std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - start).count());
    }

    void checkLimits() {
        if (stop.load(std::memory_order_relaxed)) aborted = true;
        else if (limits.max_nodes > 0 && nodes >= limits.max_nodes) aborted = true;
        else if (limits.time_ms > 0 && (nodes & 1023) == 0 && elapsedMs() >= limits.time_ms) aborted = true;
    }

    static int sideSign(const Board& b) { return b.sideToMove() == Color::White ? 1 : -1; }

    // Has this position already occurred (in the game or earlier in this line)?
    // Only positions since the last capture or pawn move can repeat.
    bool repeated(std::uint64_t key, const Meta& meta) const {
        int n = static_cast<int>(keys.size());
        int back = std::min<int>(meta.halfmove, n);
        for (int i = 2; i <= back; i += 2)
            if (keys[n - i] == key) return true;
        return false;
    }

    void generate(const Position& p, std::vector<Move>& out, bool capturesOnly) const;
    void orderMoves(std::vector<Move>& moves, const Move& ttMove, int ply) const;
    int alphaBeta(Position& p, std::uint64_t key, int depth, int alpha, int beta, int ply, bool allowNull);
    int quiesce(Position& p, int alpha, int beta, int ply, int qdepth);

    // Plays a move, searches the reply with `fn`, and takes the move back.
    template <class Fn>
    int withMove(Position& p, const Move& m, Fn fn) {
        Meta before = p.meta;
        Meta after = metaAfter(p.board, p.meta, m.from, m.to);
        if (!p.board.move(sq(m.from), sq(m.to), m.promo ? m.promo : 'q')) return -INF;  // can't happen: moves are legal
        p.meta = after;
        int score = fn(positionKey(p.board, p.meta));
        p.board.revert();
        p.meta = before;
        return score;
    }
};

void Searcher::generate(const Position& p, std::vector<Move>& out, bool capturesOnly) const {
    const Board& b = p.board;
    bool white = b.sideToMove() == Color::White;
    std::vector<posn> quiet, captures;
    for (int from = 0; from < 64; from++) {
        char piece = b.pieceAt(from / 8, from % 8);
        if (piece == EMPTY || isWhite(piece) != white) continue;
        quiet.clear();
        captures.clear();
        b.legalMoves(sq(from), quiet, captures);
        bool pawn = upper(piece) == 'P';
        auto add = [&](const posn& to, bool capture) {
            Move m;
            m.from = static_cast<std::int8_t>(from);
            m.to = static_cast<std::int8_t>(to.getRow() * 8 + to.getCol());
            m.piece = piece;
            m.victim = EMPTY;
            if (capture) {
                char target = b.pieceAt(to.getRow(), to.getCol());
                m.victim = target != EMPTY ? target : (white ? 'p' : 'P');  // en passant takes a pawn
            }
            if (pawn && (to.getRow() == 0 || to.getRow() == 7)) {
                // In the captures-only search a queen (or the rare knight) is all that matters
                for (char promo : std::string(capturesOnly ? "qn" : "qnrb")) {
                    m.promo = promo;
                    out.push_back(m);
                }
            } else {
                out.push_back(m);
            }
        };
        for (const posn& to : captures) add(to, true);
        for (const posn& to : quiet) {
            bool promotes = pawn && (to.getRow() == 0 || to.getRow() == 7);
            if (!capturesOnly || promotes) add(to, false);
        }
    }
}

void Searcher::orderMoves(std::vector<Move>& moves, const Move& ttMove, int ply) const {
    for (Move& m : moves) {
        if (m.sameAs(ttMove)) m.order = 10000000;                   // best move from an earlier search
        else if (m.victim != EMPTY)                                  // captures: biggest victim, smallest attacker
            m.order = 1000000 + 10 * pieceValue(upper(m.victim)) - pieceValue(upper(m.piece)) / 100 +
                      (m.promo == 'q' ? 900 : 0);
        else if (m.promo) m.order = m.promo == 'q' ? 900000 : 100;
        else if (ply < MAX_PLY && m.sameAs(killers[ply][0])) m.order = 800000;  // quiet moves that refuted
        else if (ply < MAX_PLY && m.sameAs(killers[ply][1])) m.order = 700000;  // a sibling position
        else m.order = history[pieceIndex(m.piece)][m.to];          // quiet moves that often worked
    }
    std::stable_sort(moves.begin(), moves.end(), [](const Move& a, const Move& b) { return a.order > b.order; });
}

// Score from the side to move's point of view when the game has ended here
bool terminalScore(const Board& b, int ply, int& score) {
    GameResult r = b.result();
    if (r == GameResult::InProgress) return false;
    score = r == GameResult::Draw ? 0 : -(MATE - ply);  // the side to move is the one checkmated
    return true;
}

// Keeps trying captures until the position is quiet, so the search never stops in
// the middle of an exchange.
int Searcher::quiesce(Position& p, int alpha, int beta, int ply, int qdepth) {
    nodes++;
    checkLimits();
    if (aborted) return 0;
    int ended;
    if (terminalScore(p.board, ply, ended)) return ended;

    bool inCheck = p.board.inCheck(p.board.sideToMove());
    int stand = sideSign(p.board) * evaluate(p.board);
    if (ply >= MAX_PLY - 1 || qdepth <= 0) return stand;

    int best = -INF;
    if (!inCheck) {  // not forced to capture: the side to move may also stand still
        if (stand >= beta) return stand;
        if (stand > alpha) alpha = stand;
        best = stand;
    }

    std::vector<Move> moves;
    generate(p, moves, !inCheck);  // in check: every move, it has to get out
    orderMoves(moves, Move(), ply);
    for (const Move& m : moves) {
        // Even winning this piece couldn't raise alpha: skip (not when in check or promoting)
        if (!inCheck && !m.promo && stand + pieceValue(upper(m.victim)) + 200 < alpha) continue;
        int score = withMove(p, m, [&](std::uint64_t) { return -quiesce(p, -beta, -alpha, ply + 1, qdepth - 1); });
        if (aborted) return 0;
        if (score > best) best = score;
        if (score > alpha) alpha = score;
        if (alpha >= beta) break;
    }
    return best;
}

int Searcher::alphaBeta(Position& p, std::uint64_t key, int depth, int alpha, int beta, int ply, bool allowNull) {
    nodes++;
    checkLimits();
    if (aborted) return 0;

    int ended;
    if (terminalScore(p.board, ply, ended)) return ended;  // mate, stalemate, 50 moves, threefold, dead draw
    if (repeated(key, p.meta)) return 0;                   // going round in circles is a draw

    const Board& b = p.board;
    Color side = b.sideToMove();
    bool inCheck = b.inCheck(side);
    if (inCheck && ply < MAX_PLY - 8) depth++;  // never stop while in check
    if (depth <= 0 || ply >= MAX_PLY - 1) return quiesce(p, alpha, beta, ply, 8);

    // Seen this position before (by another move order)? Reuse the result.
    Entry& entry = table[key & mask];
    Move ttMove;
    if (entry.key == key && entry.bound != NONE) {
        ttMove.from = entry.from; ttMove.to = entry.to; ttMove.promo = entry.promo;
        if (entry.depth >= depth) {
            int s = entry.score;
            if (s > MATE_BOUND) s -= ply; else if (s < -MATE_BOUND) s += ply;  // mate distance from here
            if (entry.bound == EXACT) return s;
            if (entry.bound == LOWER && s >= beta) return s;
            if (entry.bound == UPPER && s <= alpha) return s;
        }
    }

    bool zeroWindow = beta - alpha == 1;  // just proving a bound, not looking for the best line
    int staticEval = inCheck ? 0 : sideSign(b) * evaluate(b);

    // Near the leaves, a position that is already far above what the opponent
    // would allow isn't going to drop below it in a move or two: stop here.
    if (zeroWindow && !inCheck && depth <= 3 && beta < MATE_BOUND && beta > -MATE_BOUND &&
        staticEval - 120 * depth >= beta)
        return staticEval;

    // Null move: if we could pass and still be too good for the opponent, a real
    // move will be too. Not when in check, and not with only pawns left (zugzwang).
    if (allowNull && !inCheck && depth >= 3 && beta < MATE_BOUND && beta > -MATE_BOUND) {
        bool hasPiece = false;
        for (int i = 0; i < 64 && !hasPiece; i++) {
            char c = b.pieceAt(i / 8, i % 8);
            if (c != EMPTY && isWhite(c) == (side == Color::White)) {
                char k = upper(c);
                hasPiece = k != 'P' && k != 'K';
            }
        }
        if (hasPiece && staticEval >= beta) {
            // The engine has no "pass", so set the same position up with the other side to move
            std::string fen = b.toFEN();
            std::size_t s1 = fen.find(' '), s2 = fen.find(' ', s1 + 1), s3 = fen.find(' ', s2 + 1),
                        s4 = fen.find(' ', s3 + 1);
            std::string passed = fen.substr(0, s1) + (side == Color::White ? " b " : " w ") +
                                 fen.substr(s2 + 1, s3 - s2 - 1) + " -" + fen.substr(s4);
            Position next;
            if (next.board.loadFEN(passed)) {
                next.meta = p.meta;
                next.meta.epFile = -1;
                next.meta.halfmove = 0;  // nothing before a pass can repeat after it
                int reduction = 2 + depth / 6;
                keys.push_back(key);
                int score = -alphaBeta(next, positionKey(next.board, next.meta), depth - 1 - reduction,
                                       -beta, -beta + 1, ply + 1, false);
                keys.pop_back();
                if (aborted) return 0;
                if (score >= beta) return score > MATE_BOUND ? beta : score;
            }
        }
    }

    std::vector<Move> moves;
    generate(p, moves, false);
    if (moves.empty()) return inCheck ? -(MATE - ply) : 0;
    orderMoves(moves, ttMove, ply);

    int best = -INF, alphaStart = alpha;
    Move bestMove;
    keys.push_back(key);
    for (std::size_t i = 0; i < moves.size(); i++) {
        const Move& m = moves[i];
        int score = withMove(p, m, [&](std::uint64_t childKey) {
            if (i == 0) return -alphaBeta(p, childKey, depth - 1, -beta, -alpha, ply + 1, true);
            // Later moves are expected to be worse: prove it cheaply with a zero-width
            // window (and less depth for late quiet moves), and look properly only if wrong.
            int reduce = 0;
            if (depth >= 3 && i >= 3 && !inCheck && m.quiet()) reduce = 1 + (i >= 8) + (depth >= 6);
            int s = -alphaBeta(p, childKey, depth - 1 - reduce, -alpha - 1, -alpha, ply + 1, true);
            if (s > alpha && reduce && !aborted)
                s = -alphaBeta(p, childKey, depth - 1, -alpha - 1, -alpha, ply + 1, true);
            if (s > alpha && s < beta && !aborted)
                s = -alphaBeta(p, childKey, depth - 1, -beta, -alpha, ply + 1, true);
            return s;
        });
        if (aborted) { keys.pop_back(); return 0; }
        if (score > best) { best = score; bestMove = m; }
        if (score > alpha) alpha = score;
        if (alpha >= beta) {
            if (m.quiet() && ply < MAX_PLY) {  // remember quiet moves that cut the search short
                if (!m.sameAs(killers[ply][0])) { killers[ply][1] = killers[ply][0]; killers[ply][0] = m; }
                int& h = history[pieceIndex(m.piece)][m.to];
                h += depth * depth;
                if (h > 600000) for (auto& row : history) for (int& v : row) v /= 2;
            }
            break;
        }
    }
    keys.pop_back();

    int stored = best;
    if (stored > MATE_BOUND) stored += ply; else if (stored < -MATE_BOUND) stored -= ply;
    entry.key = key;
    entry.score = stored;
    entry.from = bestMove.from; entry.to = bestMove.to; entry.promo = bestMove.promo;
    entry.depth = static_cast<std::int8_t>(std::min(depth, 127));
    entry.bound = best >= beta ? LOWER : (best > alphaStart ? EXACT : UPPER);
    return best;
}

void Searcher::run(const Board& rootBoard, const Meta& rootMeta, ce_search_result& out) {
    Position p;
    p.board = rootBoard;
    p.meta = rootMeta;
    int sign = sideSign(p.board);
    out = ce_search_result();
    out.from = out.to = -1;

    int ended;
    if (terminalScore(p.board, 0, ended)) {  // game already over: report who won
        out.score = sign * (ended == 0 ? 0 : -MATE);
        return;
    }
    std::vector<Move> rootMoves;
    generate(p, rootMoves, false);
    if (rootMoves.empty()) return;

    // Shuffle first, so equal moves come out in a different order for each seed
    std::uint64_t rng = 0x9E3779B97F4A7C15ULL ^ (static_cast<std::uint64_t>(limits.seed) * 0xD1B54A32D192ED03ULL);
    auto nextRandom = [&]() {
        rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17;
        return rng;
    };
    for (std::size_t i = rootMoves.size(); i > 1; i--) std::swap(rootMoves[i - 1], rootMoves[nextRandom() % i]);
    orderMoves(rootMoves, Move(), 0);

    std::uint64_t rootKey = positionKey(p.board, p.meta);
    int maxDepth = std::max(1, std::min(limits.max_depth > 0 ? limits.max_depth : 64, 64));
    int margin = std::max(0, limits.tie_margin);

    struct Scored { Move move; int score; };
    std::vector<Scored> finished;  // scores from the deepest search that completed
    int finishedBest = 0;

    for (int depth = 1; depth <= maxDepth; depth++) {
        std::vector<Scored> scored;
        int best = -INF;
        keys.push_back(rootKey);
        for (std::size_t i = 0; i < rootMoves.size(); i++) {
            const Move& m = rootMoves[i];
            // Scores within `margin` of the best are found exactly, so equal moves can be told apart
            // from worse ones; anything lower only needs to be proved lower.
            int floor = best == -INF ? -INF : best - margin - 1;
            int score = withMove(p, m, [&](std::uint64_t childKey) {
                if (floor == -INF) return -alphaBeta(p, childKey, depth - 1, -INF, INF, 1, true);
                int s = -alphaBeta(p, childKey, depth - 1, -floor - 1, -floor, 1, true);
                if (s > floor && !aborted) s = -alphaBeta(p, childKey, depth - 1, -INF, -floor, 1, true);
                return s;
            });
            if (aborted) break;
            scored.push_back({m, score});
            if (score > best) best = score;
        }
        keys.pop_back();
        if (aborted) break;

        finished = scored;
        finishedBest = best;
        out.depth = depth;
        // Next time, search the best moves first
        std::stable_sort(scored.begin(), scored.end(), [](const Scored& a, const Scored& b) { return a.score > b.score; });
        for (std::size_t i = 0; i < scored.size(); i++) rootMoves[i] = scored[i].move;

        if (rootMoves.size() == 1 && limits.time_ms > 0) break;       // forced move: nothing to think about
        if (best > MATE_BOUND && MATE - best <= depth) break;         // found the quickest mate
        if (limits.time_ms > 0 && elapsedMs() * 2 >= limits.time_ms) break;  // no time for a deeper search
    }

    if (finished.empty()) {  // stopped before even depth 1 finished: any legal move
        finished.push_back({rootMoves[0], 0});
        finishedBest = 0;
    }
    // Choose among the moves that are (near enough) equally good. Mates are never traded for "close".
    int tolerance = std::abs(finishedBest) > MATE_BOUND ? 0 : margin;
    std::vector<Move> equal;
    for (const Scored& s : finished)
        if (s.score >= finishedBest - tolerance) equal.push_back(s.move);
    const Move& chosen = equal[nextRandom() % equal.size()];

    out.from = chosen.from;
    out.to = chosen.to;
    out.promotion = chosen.promo;
    out.score = sign * finishedBest;
    out.nodes = nodes;
    out.time_ms = elapsedMs();
    out.equal_moves = static_cast<int>(equal.size());
}

}  // namespace

void search(const Board& root, const Meta& rootMeta, const std::vector<std::uint64_t>& gameKeys,
            const ce_limits& limits, const std::atomic<bool>& stop, ce_search_result& out) {
    Searcher searcher(limits, stop, gameKeys);
    searcher.run(root, rootMeta, out);
}

}  // namespace ai
