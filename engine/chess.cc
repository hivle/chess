#include "chess.h"
#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <sstream>
#include <stdexcept>

namespace {

const char EMPTY = ' ';

bool isWhitePiece(char c) { return c >= 'A' && c <= 'Z'; }
bool isBlackPiece(char c) { return c >= 'a' && c <= 'z'; }
bool belongsTo(char c, Color side) { return side == Color::White ? isWhitePiece(c) : isBlackPiece(c); }
char upper(char c) { return static_cast<char>(std::toupper(static_cast<unsigned char>(c))); }
char lower(char c) { return static_cast<char>(std::tolower(static_cast<unsigned char>(c))); }
// The letter for a piece type on a given side, e.g. pieceFor('n', Color::White) == 'N'
char pieceFor(char type, Color side) { return side == Color::White ? upper(type) : lower(type); }

char at(const BoardArray& b, posn p) { return b[p.getRow()][p.getCol()]; }
char& at(BoardArray& b, posn p) { return b[p.getRow()][p.getCol()]; }
posn offset(posn p, int dRow, int dCol) { return posn(p.getRow() + dRow, p.getCol() + dCol); }

// Squares used by castling
const posn A1(7, 0), B1(7, 1), C1(7, 2), D1(7, 3), E1(7, 4), F1(7, 5), G1(7, 6), H1(7, 7);
const posn A8(0, 0), B8(0, 1), C8(0, 2), D8(0, 3), E8(0, 4), F8(0, 5), G8(0, 6), H8(0, 7);

const Direction ROOK_DIRS[] = {up, down, left, right};
const Direction BISHOP_DIRS[] = {upleft, upright, downleft, downright};
const Direction KING_DIRS[] = {upleft, up, upright, left, right, downleft, down, downright};
const int KNIGHT_JUMPS[8][2] = {{-2, -1}, {-2, 1}, {-1, -2}, {-1, 2}, {1, -2}, {1, 2}, {2, -1}, {2, 1}};

// Is the first piece along each ray from `sq` one of the given attackers?
bool rayAttacked(const BoardArray& b, posn sq, const Direction (&dirs)[4], char attacker1, char attacker2) {
    for (Direction d : dirs) {
        for (posn p = sq.goDir(d); p.valid(); p = p.goDir(d)) {
            char c = at(b, p);
            if (c == EMPTY) continue;
            if (c == attacker1 || c == attacker2) return true;
            break;  // blocked by some other piece
        }
    }
    return false;
}

// Is `sq` attacked by any piece of color `by`? Works outward from the square,
// asking "is there an enemy piece that could reach here?" for each piece type.
bool attacked(const BoardArray& b, posn sq, Color by) {
    // A white pawn attacks diagonally upward, so it would sit one row below the square
    int pawnRow = by == Color::White ? 1 : -1;
    for (int dCol : {-1, 1}) {
        posn p = offset(sq, pawnRow, dCol);
        if (p.valid() && at(b, p) == pieceFor('p', by)) return true;
    }
    for (const auto& jump : KNIGHT_JUMPS) {
        posn p = offset(sq, jump[0], jump[1]);
        if (p.valid() && at(b, p) == pieceFor('n', by)) return true;
    }
    for (Direction d : KING_DIRS) {
        posn p = sq.goDir(d);
        if (p.valid() && at(b, p) == pieceFor('k', by)) return true;
    }
    return rayAttacked(b, sq, ROOK_DIRS, pieceFor('r', by), pieceFor('q', by)) ||
           rayAttacked(b, sq, BISHOP_DIRS, pieceFor('b', by), pieceFor('q', by));
}

posn findKing(const BoardArray& b, Color side) {
    char king = pieceFor('k', side);
    for (int r = 0; r < 8; r++)
        for (int c = 0; c < 8; c++)
            if (b[r][c] == king) return posn(r, c);
    return posn(-1, -1);  // no king: only possible in a hand-made position
}

bool kingInCheck(const BoardArray& b, Color side) {
    posn king = findKing(b, side);
    return king.valid() && attacked(b, king, opponent(side));
}

// Applies a move to a position without checking legality. Handles castling, en passant,
// promotion, castling rights and the move counters, then switches the side to move.
void applyMove(State& s, posn from, posn to, char promotion) {
    BoardArray& b = s.board;
    char piece = at(b, from);
    char type = upper(piece);
    Color side = s.toMove;
    bool capture = at(b, to) != EMPTY;

    // En passant: the captured pawn sits beside the moving pawn, not on the target square
    if (type == 'P' && s.enPassant && to == *s.enPassant && from.getCol() != to.getCol()) {
        at(b, posn(from.getRow(), to.getCol())) = EMPTY;
        capture = true;
    }

    at(b, to) = piece;
    at(b, from) = EMPTY;

    if (type == 'P' && (to.getRow() == 0 || to.getRow() == 7))
        at(b, to) = pieceFor(promotion, side);

    // Castling is a king move of two squares; bring the rook across too
    if (type == 'K' && std::abs(to.getCol() - from.getCol()) == 2) {
        bool kingside = to.getCol() > from.getCol();
        posn rookFrom(from.getRow(), kingside ? 7 : 0);
        posn rookTo(from.getRow(), kingside ? 5 : 3);
        at(b, rookTo) = at(b, rookFrom);
        at(b, rookFrom) = EMPTY;
    }

    // Castling rights end when the king moves, or a rook leaves or is captured on its corner
    if (piece == 'K') s.whiteKingside = s.whiteQueenside = false;
    if (piece == 'k') s.blackKingside = s.blackQueenside = false;
    for (posn sq : {from, to}) {
        if (sq == H1) s.whiteKingside = false;
        if (sq == A1) s.whiteQueenside = false;
        if (sq == H8) s.blackKingside = false;
        if (sq == A8) s.blackQueenside = false;
    }

    // Record the en passant square after a two-square pawn push, but only when an enemy
    // pawn stands next to it; otherwise identical positions would look different.
    s.enPassant.reset();
    if (type == 'P' && std::abs(to.getRow() - from.getRow()) == 2) {
        for (int dCol : {-1, 1}) {
            posn beside = offset(to, 0, dCol);
            if (beside.valid() && at(b, beside) == pieceFor('p', opponent(side)))
                s.enPassant = posn((from.getRow() + to.getRow()) / 2, from.getCol());
        }
    }

    s.halfmoveClock = (type == 'P' || capture) ? 0 : s.halfmoveClock + 1;
    if (side == Color::Black) s.fullmove++;
    s.toMove = opponent(side);
}

}  // namespace

// --- State ---

State::State()
    : board{{
          {'r', 'n', 'b', 'q', 'k', 'b', 'n', 'r'},
          {'p', 'p', 'p', 'p', 'p', 'p', 'p', 'p'},
          {' ', ' ', ' ', ' ', ' ', ' ', ' ', ' '},
          {' ', ' ', ' ', ' ', ' ', ' ', ' ', ' '},
          {' ', ' ', ' ', ' ', ' ', ' ', ' ', ' '},
          {' ', ' ', ' ', ' ', ' ', ' ', ' ', ' '},
          {'P', 'P', 'P', 'P', 'P', 'P', 'P', 'P'},
          {'R', 'N', 'B', 'Q', 'K', 'B', 'N', 'R'},
      }} {}

bool State::samePosition(const State& o) const {
    return board == o.board && toMove == o.toMove &&
           whiteKingside == o.whiteKingside && whiteQueenside == o.whiteQueenside &&
           blackKingside == o.blackKingside && blackQueenside == o.blackQueenside &&
           enPassant == o.enPassant;
}

// --- Board: queries ---

Board::Board() {}

bool Board::inCheck(Color side) const { return kingInCheck(state.board, side); }

posn Board::locateKing(Color side) const { return findKing(state.board, side); }

void Board::pseudoMoves(posn from, std::vector<posn>& out) const {
    const BoardArray& b = state.board;
    char piece = at(b, from);
    if (piece == EMPTY) return;
    Color side = isWhitePiece(piece) ? Color::White : Color::Black;
    Color enemy = opponent(side);

    auto slide = [&](const Direction (&dirs)[4]) {
        for (Direction d : dirs) {
            for (posn p = from.goDir(d); p.valid(); p = p.goDir(d)) {
                if (belongsTo(at(b, p), side)) break;  // own piece blocks
                out.push_back(p);
                if (at(b, p) != EMPTY) break;          // capture, can't go further
            }
        }
    };
    auto stepTo = [&](posn p) {
        if (p.valid() && !belongsTo(at(b, p), side)) out.push_back(p);
    };

    switch (upper(piece)) {
        case 'P': {
            int forward = side == Color::White ? -1 : 1;
            int startRow = side == Color::White ? 6 : 1;
            posn one = offset(from, forward, 0);
            if (one.valid() && at(b, one) == EMPTY) {
                out.push_back(one);
                posn two = offset(from, 2 * forward, 0);
                if (from.getRow() == startRow && at(b, two) == EMPTY) out.push_back(two);
            }
            for (int dCol : {-1, 1}) {
                posn diag = offset(from, forward, dCol);
                if (!diag.valid()) continue;
                bool enPassant = state.enPassant && diag == *state.enPassant;
                if (belongsTo(at(b, diag), enemy) || enPassant) out.push_back(diag);
            }
            break;
        }
        case 'N':
            for (const auto& jump : KNIGHT_JUMPS) stepTo(offset(from, jump[0], jump[1]));
            break;
        case 'B': slide(BISHOP_DIRS); break;
        case 'R': slide(ROOK_DIRS); break;
        case 'Q': slide(BISHOP_DIRS); slide(ROOK_DIRS); break;
        case 'K': {
            for (Direction d : KING_DIRS) stepTo(from.goDir(d));

            // Castling: king and rook on their home squares, the squares between them empty,
            // and the king not in check and not crossing or landing on an attacked square.
            bool white = side == Color::White;
            if (from != (white ? E1 : E8) || attacked(b, from, enemy)) break;
            char rook = pieceFor('r', side);
            bool kingside = white ? state.whiteKingside : state.blackKingside;
            bool queenside = white ? state.whiteQueenside : state.blackQueenside;
            posn fSq = white ? F1 : F8, gSq = white ? G1 : G8, hSq = white ? H1 : H8;
            posn dSq = white ? D1 : D8, cSq = white ? C1 : C8, bSq = white ? B1 : B8, aSq = white ? A1 : A8;
            if (kingside && at(b, hSq) == rook && at(b, fSq) == EMPTY && at(b, gSq) == EMPTY &&
                !attacked(b, fSq, enemy) && !attacked(b, gSq, enemy))
                out.push_back(gSq);
            if (queenside && at(b, aSq) == rook && at(b, dSq) == EMPTY && at(b, cSq) == EMPTY &&
                at(b, bSq) == EMPTY && !attacked(b, dSq, enemy) && !attacked(b, cSq, enemy))
                out.push_back(cSq);
            break;
        }
    }
}

void Board::legalMoves(posn from, std::vector<posn>& quiet, std::vector<posn>& captures) const {
    if (!from.valid()) return;
    char piece = at(state.board, from);
    if (!belongsTo(piece, state.toMove)) return;

    std::vector<posn> candidates;
    pseudoMoves(from, candidates);
    for (const posn& to : candidates) {
        // Try the move on a copy of the position; skip it if our own king is left in check
        State trial = state;
        applyMove(trial, from, to, 'q');
        if (kingInCheck(trial.board, state.toMove)) continue;

        bool enPassant = upper(piece) == 'P' && to.getCol() != from.getCol();
        bool isCapture = at(state.board, to) != EMPTY || enPassant;
        (isCapture ? captures : quiet).push_back(to);
    }
}

bool Board::hasLegalMove() const {
    std::vector<posn> quiet, captures;
    for (int r = 0; r < 8; r++) {
        for (int c = 0; c < 8; c++) {
            if (!belongsTo(state.board[r][c], state.toMove)) continue;
            legalMoves(posn(r, c), quiet, captures);
            if (!quiet.empty() || !captures.empty()) return true;
        }
    }
    return false;
}

// Neither side can ever checkmate: only kings left, plus at most one knight or bishop,
// or any number of bishops that all stand on the same square color.
bool Board::insufficientMaterial() const {
    int knights = 0, bishops = 0;
    bool bishopOnLight = false, bishopOnDark = false;
    for (int r = 0; r < 8; r++) {
        for (int c = 0; c < 8; c++) {
            switch (upper(state.board[r][c])) {
                case EMPTY: case 'K': break;
                case 'N': knights++; break;
                case 'B':
                    bishops++;
                    ((r + c) % 2 == 0 ? bishopOnLight : bishopOnDark) = true;
                    break;
                default: return false;  // a pawn, rook or queen can still mate
            }
        }
    }
    if (knights + bishops <= 1) return true;
    return knights == 0 && !(bishopOnLight && bishopOnDark);
}

// --- Board: making moves ---

void Board::play(posn from, posn to, char promotion) {
    history.push_back(state);
    applyMove(state, from, to, promotion);
}

bool Board::move(posn from, posn to, char promotion) {
    if (gameResult != GameResult::InProgress || !from.valid() || !to.valid()) return false;
    promotion = lower(promotion);
    if (promotion != 'q' && promotion != 'r' && promotion != 'b' && promotion != 'n') return false;

    std::vector<posn> quiet, captures;
    legalMoves(from, quiet, captures);
    if (std::find(quiet.begin(), quiet.end(), to) == quiet.end() &&
        std::find(captures.begin(), captures.end(), to) == captures.end())
        return false;

    play(from, to, promotion);
    updateResult();
    return true;
}

void Board::updateResult() {
    gameResult = GameResult::InProgress;
    if (!hasLegalMove()) {
        if (inCheck(state.toMove))  // checkmate
            gameResult = state.toMove == Color::White ? GameResult::BlackWins : GameResult::WhiteWins;
        else                        // stalemate
            gameResult = GameResult::Draw;
        return;
    }
    long repeats = std::count_if(history.begin(), history.end(),
                                 [&](const State& old) { return old.samePosition(state); });
    if (state.halfmoveClock >= 100 ||  // fifty-move rule
        repeats >= 2 ||                // threefold repetition: 2 earlier + this one
        insufficientMaterial())
        gameResult = GameResult::Draw;
}

bool Board::tryMove(posn from, posn to, char promotion) {
    Color mover = state.toMove;
    history.push_back(state);
    applyMove(state, from, to, lower(promotion));
    if (kingInCheck(state.board, mover)) {  // illegal after all: put the position back
        state = history.back();
        history.pop_back();
        return false;
    }
    return true;
}

void Board::passMove() {
    history.push_back(state);
    state.enPassant.reset();  // the chance to capture en passant lasts one move only
    state.toMove = opponent(state.toMove);
}

bool Board::revert() {
    if (history.empty()) return false;
    state = history.back();
    history.pop_back();
    gameResult = GameResult::InProgress;
    return true;
}

long Board::perft(int depth) {
    if (depth <= 0) return 1;
    long nodes = 0;
    std::vector<posn> quiet, captures;
    for (int r = 0; r < 8; r++) {
        for (int c = 0; c < 8; c++) {
            char piece = state.board[r][c];
            if (!belongsTo(piece, state.toMove)) continue;
            posn from(r, c);
            quiet.clear();
            captures.clear();
            legalMoves(from, quiet, captures);
            quiet.insert(quiet.end(), captures.begin(), captures.end());
            for (const posn& to : quiet) {
                bool promotes = upper(piece) == 'P' && (to.getRow() == 0 || to.getRow() == 7);
                for (char promo : std::string(promotes ? "qrbn" : "q")) {
                    if (depth == 1) { nodes++; continue; }
                    play(from, to, promo);
                    nodes += perft(depth - 1);
                    state = history.back();
                    history.pop_back();
                }
            }
        }
    }
    return nodes;
}

// --- FEN ---

bool Board::loadFEN(const std::string& fen) {
    std::istringstream in(fen);
    std::vector<std::string> field;
    for (std::string token; in >> token;) field.push_back(token);
    if (field.size() < 2 || field.size() > 6) return false;
    while (field.size() < 6) field.push_back(field.size() == 5 ? "1" : field.size() == 4 ? "0" : "-");

    State s;
    // 1. Piece placement, rank 8 first, e.g. "rnbqkbnr/pppppppp/8/..."
    int row = 0, col = 0, whiteKings = 0, blackKings = 0;
    for (char ch : field[0]) {
        if (ch == '/') {
            if (col != 8 || ++row > 7) return false;
            col = 0;
        } else if (ch >= '1' && ch <= '8') {
            for (int i = 0; i < ch - '0'; i++) {
                if (col > 7) return false;
                s.board[row][col++] = EMPTY;
            }
        } else if (std::string("KQRBNPkqrbnp").find(ch) != std::string::npos) {
            if (col > 7) return false;
            if ((ch == 'P' || ch == 'p') && (row == 0 || row == 7)) return false;  // pawns can't be on the end ranks
            whiteKings += ch == 'K';
            blackKings += ch == 'k';
            s.board[row][col++] = ch;
        } else {
            return false;
        }
    }
    if (row != 7 || col != 8 || whiteKings != 1 || blackKings != 1) return false;

    // 2. Side to move
    if (field[1] != "w" && field[1] != "b") return false;
    s.toMove = field[1] == "w" ? Color::White : Color::Black;

    // 3. Castling rights, e.g. "KQkq" or "-"
    s.whiteKingside = s.whiteQueenside = s.blackKingside = s.blackQueenside = false;
    if (field[2] != "-") {
        for (char ch : field[2]) {
            switch (ch) {
                case 'K': s.whiteKingside = true; break;
                case 'Q': s.whiteQueenside = true; break;
                case 'k': s.blackKingside = true; break;
                case 'q': s.blackQueenside = true; break;
                default: return false;
            }
        }
    }

    // 4. En passant square, e.g. "e3" or "-". Kept only if a pawn could actually capture there.
    if (field[3] != "-") {
        posn ep(-1, -1);
        try { ep = posn(field[3]); } catch (const std::invalid_argument&) { return false; }
        if (ep.getRow() != (s.toMove == Color::White ? 2 : 5)) return false;
        int capturerRow = s.toMove == Color::White ? 1 : -1;
        for (int dCol : {-1, 1}) {
            posn p = offset(ep, capturerRow, dCol);
            if (p.valid() && at(s.board, p) == pieceFor('p', s.toMove)) s.enPassant = ep;
        }
    }

    // 5-6. Move counters
    try {
        size_t used = 0;
        s.halfmoveClock = std::stoi(field[4], &used);
        if (used != field[4].size() || s.halfmoveClock < 0) return false;
        s.fullmove = std::stoi(field[5], &used);
        if (used != field[5].size() || s.fullmove < 1) return false;
    } catch (const std::exception&) {
        return false;
    }

    // The side that just moved can't be left in check
    if (kingInCheck(s.board, opponent(s.toMove))) return false;

    state = s;
    history.clear();
    updateResult();
    return true;
}

std::string Board::toFEN() const {
    std::string out;
    for (int r = 0; r < 8; r++) {
        int empties = 0;
        for (int c = 0; c < 8; c++) {
            char ch = state.board[r][c];
            if (ch == EMPTY) { empties++; continue; }
            if (empties) out += static_cast<char>('0' + empties);
            empties = 0;
            out += ch;
        }
        if (empties) out += static_cast<char>('0' + empties);
        if (r < 7) out += '/';
    }
    out += state.toMove == Color::White ? " w " : " b ";
    std::string castling;
    if (state.whiteKingside) castling += 'K';
    if (state.whiteQueenside) castling += 'Q';
    if (state.blackKingside) castling += 'k';
    if (state.blackQueenside) castling += 'q';
    out += castling.empty() ? "-" : castling;
    out += ' ';
    out += state.enPassant ? state.enPassant->name() : "-";
    out += ' ' + std::to_string(state.halfmoveClock) + ' ' + std::to_string(state.fullmove);
    return out;
}
