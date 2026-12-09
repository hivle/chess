#ifndef CHESS_H
#define CHESS_H

#include <array>
#include <optional>
#include <string>
#include <vector>
#include "posn.h"

enum class Color { White, Black };
inline Color opponent(Color c) { return c == Color::White ? Color::Black : Color::White; }

enum class GameResult { InProgress, WhiteWins, BlackWins, Draw };

// Pieces are letters: uppercase = White, lowercase = Black (K Q R B N P). ' ' = empty square.
using BoardArray = std::array<std::array<char, 8>, 8>;

// Everything that defines a position. Board keeps one of these per move for undo and repetition.
struct State {
    BoardArray board;
    Color toMove = Color::White;
    bool whiteKingside = true, whiteQueenside = true;   // castling rights
    bool blackKingside = true, blackQueenside = true;
    std::optional<posn> enPassant;  // square a pawn may capture onto en passant, if any
    int halfmoveClock = 0;          // half-moves since the last capture or pawn move (50-move rule)
    int fullmove = 1;               // move number, increases after Black moves

    State();  // standard starting position
    // Same position for repetition purposes (ignores the two move counters)
    bool samePosition(const State& other) const;
};

class Board {
public:
    Board();  // standard starting position

    // Set up a position from FEN, e.g. "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1".
    // Returns false (and leaves the board unchanged) if the text is not a valid position.
    bool loadFEN(const std::string& fen);
    std::string toFEN() const;

    Color sideToMove() const { return state.toMove; }
    char pieceAt(int row, int col) const { return state.board[row][col]; }  // ' ' if empty
    GameResult result() const { return gameResult; }
    bool inCheck(Color side) const;
    posn locateKing(Color side) const;

    // Legal destinations for the piece on `from`, if it belongs to the side to move.
    // quiet = moves to an empty square (including castling); captures = moves that take a piece.
    void legalMoves(posn from, std::vector<posn>& quiet, std::vector<posn>& captures) const;

    // Plays a legal move and updates result() (checkmate, stalemate, draws).
    // promotion: 'q', 'r', 'b' or 'n' (either case); only used when a pawn reaches the last rank.
    // Returns false and changes nothing if the move is illegal or the game is over.
    bool move(posn from, posn to, char promotion = 'q');

    bool revert();  // undo the last move; false if there is nothing to undo

    // Counts every legal move sequence of the given length (each promotion choice counts separately).
    // Used by the tests to check move generation against published totals.
    long perft(int depth);

    // --- Fast interface, for programs that search ahead (a computer opponent) ---
    // move() checks everything on every move, which is what a game needs. A search
    // tries millions of moves and takes nearly all of them straight back, so these
    // skip the bookkeeping: result() is not updated and repetitions are not counted.

    // The whole position: board, side to move, castling rights, en passant square, clocks.
    const State& position() const { return state; }

    // Adds to `out` every square the piece on `from` could move to, ignoring whether
    // its own king would be left in check. (Castling is fully checked already.)
    void pseudoMoves(posn from, std::vector<posn>& out) const;

    // Plays a move that came from pseudoMoves(). Returns false, changing nothing, if it
    // leaves the mover's own king in check. Take it back with revert().
    bool tryMove(posn from, posn to, char promotion = 'q');

    // Hands the move to the other side without moving a piece (a "null move").
    // The move counters are left alone. Take it back with revert().
    void passMove();

private:
    State state;
    std::vector<State> history;  // positions before each move, oldest first
    GameResult gameResult = GameResult::InProgress;

    void play(posn from, posn to, char promotion);              // apply a move and remember the old state
    void updateResult();
    bool hasLegalMove() const;
    bool insufficientMaterial() const;
};

#endif
