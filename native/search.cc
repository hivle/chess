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

std::uint64_t positionKey(const Board& b) {
    const State& s = b.position();
    std::uint64_t key = 0;
    for (int i = 0; i < 64; i++) {
        int p = pieceIndex(s.board[i / 8][i % 8]);
        if (p >= 0) key ^= ZOBRIST.piece[p][i];
    }
    if (s.toMove == Color::Black) key ^= ZOBRIST.blackToMove;
    int castle = (s.whiteKingside ? 1 : 0) | (s.whiteQueenside ? 2 : 0) |
                 (s.blackKingside ? 4 : 0) | (s.blackQueenside ? 8 : 0);
    key ^= ZOBRIST.castle[castle];
    if (s.enPassant) key ^= ZOBRIST.epFile[s.enPassant->getCol()];
    return key;
}

// -------------------------------------------------------------------- search
// Uses the engine's fast interface: pseudoMoves() lists candidate moves, tryMove()
// plays one (refusing it if it leaves the king in check) and revert() takes it back.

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

    void run(const Board& rootBoard, ce_search_result& out);

private:
    const ce_limits& limits;
    const std::atomic<bool>& stop;
    std::vector<std::uint64_t> keys;   // earlier game positions, then the current search path
    std::size_t keyFloor = 0;          // positions before this index can't repeat (they precede a null move)
    std::vector<Entry> table;
    std::size_t mask = 0;
    Move killers[MAX_PLY][2];
    int history[12][64];
    std::vector<Move> lists[MAX_PLY + 1];  // one move list per depth of the search, reused
    std::vector<posn> targets;             // scratch space for generate()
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
    bool repeated(std::uint64_t key, const Board& b) const {
        int n = static_cast<int>(keys.size());
        int back = std::min<int>(b.position().halfmoveClock, n - static_cast<int>(keyFloor));
        for (int i = 2; i <= back; i += 2)
            if (keys[n - i] == key) return true;
        return false;
    }

    void generate(const Board& b, std::vector<Move>& out, bool capturesOnly);
    void orderMoves(std::vector<Move>& moves, const Move& ttMove, int ply) const;
    bool hasLegalMove(Board& b);
    int alphaBeta(Board& b, std::uint64_t key, int depth, int alpha, int beta, int ply, bool allowNull);
    int quiesce(Board& b, int alpha, int beta, int ply, int qdepth);

    static bool play(Board& b, const Move& m) { return b.tryMove(sq(m.from), sq(m.to), m.promo ? m.promo : 'q'); }
};

// Candidate moves for the side to move. Some may leave the king in check: tryMove() refuses those.
void Searcher::generate(const Board& b, std::vector<Move>& out, bool capturesOnly) {
    const State& s = b.position();
    bool white = s.toMove == Color::White;
    out.clear();
    for (int from = 0; from < 64; from++) {
        char piece = s.board[from / 8][from % 8];
        if (piece == EMPTY || isWhite(piece) != white) continue;
        bool pawn = piece == 'P' || piece == 'p';
        targets.clear();
        b.pseudoMoves(sq(from), targets);
        for (const posn& to : targets) {
            Move m;
            m.from = static_cast<std::int8_t>(from);
            m.to = static_cast<std::int8_t>(to.getRow() * 8 + to.getCol());
            m.piece = piece;
            m.victim = s.board[to.getRow()][to.getCol()];
            if (pawn && m.victim == EMPTY && to.getCol() != from % 8) m.victim = white ? 'p' : 'P';  // en passant
            bool promotes = pawn && (to.getRow() == 0 || to.getRow() == 7);
            if (capturesOnly && m.victim == EMPTY && !promotes) continue;
            if (promotes) {
                // In the captures-only search a queen (or the rare knight) is all that matters
                for (char promo : std::string(capturesOnly ? "qn" : "qnrb")) {
                    m.promo = promo;
                    out.push_back(m);
                }
            } else {
                out.push_back(m);
            }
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

bool Searcher::hasLegalMove(Board& b) {
    std::vector<Move>& moves = lists[MAX_PLY];
    generate(b, moves, false);
    for (const Move& m : moves)
        if (play(b, m)) { b.revert(); return true; }
    return false;
}

// Keeps trying captures until the position is quiet, so the search never stops in
// the middle of an exchange.
int Searcher::quiesce(Board& b, int alpha, int beta, int ply, int qdepth) {
    nodes++;
    checkLimits();
    if (aborted) return 0;

    bool inCheck = b.inCheck(b.sideToMove());
    int stand = sideSign(b) * evaluate(b);
    if (ply >= MAX_PLY - 1 || (qdepth <= 0 && !inCheck)) return stand;

    int best = -INF;
    if (!inCheck) {  // not forced to capture: the side to move may also stand still
        if (stand >= beta) return stand;
        if (stand > alpha) alpha = stand;
        best = stand;
    }

    std::vector<Move>& moves = lists[ply];
    generate(b, moves, !inCheck);  // in check: every move, it has to get out
    orderMoves(moves, Move(), ply);
    int legal = 0;
    for (std::size_t i = 0; i < moves.size(); i++) {
        const Move m = moves[i];
        // Even winning this piece couldn't raise alpha: skip (not when in check or promoting)
        if (!inCheck && !m.promo && stand + pieceValue(upper(m.victim)) + 200 < alpha) continue;
        if (!play(b, m)) continue;
        legal++;
        int score = -quiesce(b, -beta, -alpha, ply + 1, qdepth - 1);
        b.revert();
        if (aborted) return 0;
        if (score > best) best = score;
        if (score > alpha) alpha = score;
        if (alpha >= beta) break;
    }
    if (inCheck && legal == 0) return -(MATE - ply);  // checkmate
    return best;
}

int Searcher::alphaBeta(Board& b, std::uint64_t key, int depth, int alpha, int beta, int ply, bool allowNull) {
    nodes++;
    checkLimits();
    if (aborted) return 0;

    const State& s = b.position();
    Color side = s.toMove;
    bool inCheck = b.inCheck(side);
    // Draws by rule: going round in circles, or fifty moves without progress
    // (unless this very position is checkmate, which comes first)
    if (repeated(key, b)) return 0;
    if (s.halfmoveClock >= 100) return (inCheck && !hasLegalMove(b)) ? -(MATE - ply) : 0;

    if (inCheck && ply < MAX_PLY - 8) depth++;  // never stop while in check
    if (depth <= 0 || ply >= MAX_PLY - 1) return quiesce(b, alpha, beta, ply, 8);

    // Seen this position before (by another move order)? Reuse the result.
    Entry& entry = table[key & mask];
    Move ttMove;
    if (entry.key == key && entry.bound != NONE) {
        ttMove.from = entry.from; ttMove.to = entry.to; ttMove.promo = entry.promo;
        if (entry.depth >= depth) {
            int v = entry.score;
            if (v > MATE_BOUND) v -= ply; else if (v < -MATE_BOUND) v += ply;  // mate distance from here
            if (entry.bound == EXACT) return v;
            if (entry.bound == LOWER && v >= beta) return v;
            if (entry.bound == UPPER && v <= alpha) return v;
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
    if (allowNull && !inCheck && depth >= 3 && beta < MATE_BOUND && beta > -MATE_BOUND && staticEval >= beta) {
        bool hasPiece = false;
        for (int i = 0; i < 64 && !hasPiece; i++) {
            char c = s.board[i / 8][i % 8];
            if (c != EMPTY && isWhite(c) == (side == Color::White)) hasPiece = c != 'P' && c != 'p' && c != 'K' && c != 'k';
        }
        if (hasPiece) {
            int reduction = 2 + depth / 6;
            b.passMove();
            keys.push_back(key);
            std::size_t floorBefore = keyFloor;
            keyFloor = keys.size();  // nothing from before a pass can be "repeated" after it
            int score = -alphaBeta(b, positionKey(b), depth - 1 - reduction, -beta, -beta + 1, ply + 1, false);
            keyFloor = floorBefore;
            keys.pop_back();
            b.revert();
            if (aborted) return 0;
            if (score >= beta) return score > MATE_BOUND ? beta : score;
        }
    }

    std::vector<Move>& moves = lists[ply];
    generate(b, moves, false);
    orderMoves(moves, ttMove, ply);

    int best = -INF, alphaStart = alpha, legal = 0;
    Move bestMove;
    keys.push_back(key);
    for (std::size_t i = 0; i < moves.size(); i++) {
        const Move m = moves[i];
        if (!play(b, m)) continue;  // would leave our king in check
        std::uint64_t childKey = positionKey(b);
        int score;
        if (legal == 0) {
            score = -alphaBeta(b, childKey, depth - 1, -beta, -alpha, ply + 1, true);
        } else {
            // Later moves are expected to be worse: prove it cheaply with a zero-width
            // window (and less depth for late quiet moves), and look properly only if wrong.
            int reduce = 0;
            if (depth >= 3 && legal >= 3 && !inCheck && m.quiet()) reduce = 1 + (legal >= 8) + (depth >= 6);
            score = -alphaBeta(b, childKey, depth - 1 - reduce, -alpha - 1, -alpha, ply + 1, true);
            if (score > alpha && reduce && !aborted)
                score = -alphaBeta(b, childKey, depth - 1, -alpha - 1, -alpha, ply + 1, true);
            if (score > alpha && score < beta && !aborted)
                score = -alphaBeta(b, childKey, depth - 1, -beta, -alpha, ply + 1, true);
        }
        b.revert();
        legal++;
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
    if (legal == 0) return inCheck ? -(MATE - ply) : 0;  // checkmate or stalemate

    int stored = best;
    if (stored > MATE_BOUND) stored += ply; else if (stored < -MATE_BOUND) stored -= ply;
    entry.key = key;
    entry.score = stored;
    entry.from = bestMove.from; entry.to = bestMove.to; entry.promo = bestMove.promo;
    entry.depth = static_cast<std::int8_t>(std::min(depth, 127));
    entry.bound = best >= beta ? LOWER : (best > alphaStart ? EXACT : UPPER);
    return best;
}

void Searcher::run(const Board& rootBoard, ce_search_result& out) {
    Board b = rootBoard;
    int sign = sideSign(b);
    out = ce_search_result();
    out.from = out.to = -1;

    // The legal moves at the root
    std::vector<Move> rootMoves;
    {
        std::vector<Move> candidates;
        generate(b, candidates, false);
        for (const Move& m : candidates)
            if (play(b, m)) { b.revert(); rootMoves.push_back(m); }
    }
    if (rootMoves.empty()) {  // game over: checkmate or stalemate
        out.score = b.inCheck(b.sideToMove()) ? sign * -MATE : 0;
        return;
    }

    // Shuffle first, so equal moves come out in a different order for each seed
    std::uint64_t rng = 0x9E3779B97F4A7C15ULL ^ (static_cast<std::uint64_t>(limits.seed) * 0xD1B54A32D192ED03ULL);
    auto nextRandom = [&]() {
        rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17;
        return rng;
    };
    for (std::size_t i = rootMoves.size(); i > 1; i--) std::swap(rootMoves[i - 1], rootMoves[nextRandom() % i]);
    orderMoves(rootMoves, Move(), 0);

    std::uint64_t rootKey = positionKey(b);
    int maxDepth = std::max(1, std::min(limits.max_depth > 0 ? limits.max_depth : 64, 64));
    int margin = std::max(0, limits.tie_margin);

    struct Scored { Move move; int score; };
    std::vector<Scored> finished;  // scores from the deepest search that completed
    int finishedBest = 0;

    for (int depth = 1; depth <= maxDepth; depth++) {
        std::vector<Scored> scored;
        int best = -INF;
        keys.push_back(rootKey);
        for (const Move& m : rootMoves) {
            // Scores within `margin` of the best are found exactly, so equal moves can be told apart
            // from worse ones; anything lower only needs to be proved lower.
            int floor = best == -INF ? -INF : best - margin - 1;
            play(b, m);
            std::uint64_t childKey = positionKey(b);
            int score;
            if (floor == -INF) {
                score = -alphaBeta(b, childKey, depth - 1, -INF, INF, 1, true);
            } else {
                score = -alphaBeta(b, childKey, depth - 1, -floor - 1, -floor, 1, true);
                if (score > floor && !aborted) score = -alphaBeta(b, childKey, depth - 1, -INF, -floor, 1, true);
            }
            b.revert();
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
        std::stable_sort(scored.begin(), scored.end(), [](const Scored& x, const Scored& y) { return x.score > y.score; });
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
    for (const Scored& x : finished)
        if (x.score >= finishedBest - tolerance) equal.push_back(x.move);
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

void search(const Board& root, const std::vector<std::uint64_t>& gameKeys,
            const ce_limits& limits, const std::atomic<bool>& stop, ce_search_result& out) {
    Searcher searcher(limits, stop, gameKeys);
    searcher.run(root, out);
}

}  // namespace ai
