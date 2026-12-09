// Engine tests. Run with `make test`.
// Plays known games and counts legal move trees (perft) against published totals.
#include <chrono>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include "chess.h"
#include "posn.h"

static int failures = 0;

static void check(const std::string& name, bool ok) {
    std::cout << (ok ? "  pass  " : "  FAIL  ") << name << "\n";
    if (!ok) failures++;
}

// Play space-separated moves like "e2e4 e7e5 e7e8q". Returns false if any move is rejected.
static bool play(Board& b, const std::string& moves) {
    std::istringstream in(moves);
    std::string m;
    while (in >> m) {
        char promo = m.size() == 5 ? m[4] : 'q';
        if (!b.move(posn(m.substr(0, 2)), posn(m.substr(2, 2)), promo)) {
            std::cout << "        (rejected " << m << ")\n";
            return false;
        }
    }
    return true;
}

static void perftCheck(const std::string& name, Board& b, const std::vector<long>& expected) {
    for (size_t d = 1; d <= expected.size(); d++) {
        auto start = std::chrono::steady_clock::now();
        long got = b.perft(static_cast<int>(d));
        double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        char label[160];
        std::snprintf(label, sizeof label, "perft %s depth %zu = %ld (expected %ld, %.2fs)",
                      name.c_str(), d, got, expected[d - 1], secs);
        check(label, got == expected[d - 1]);
    }
}

// perft again, but through the fast interface a search uses (pseudoMoves + tryMove + revert).
static long fastPerft(Board& b, int depth) {
    if (depth == 0) return 1;
    long nodes = 0;
    Color side = b.sideToMove();
    std::vector<posn> targets;
    for (int r = 0; r < 8; r++) {
        for (int c = 0; c < 8; c++) {
            char piece = b.pieceAt(r, c);
            bool mine = side == Color::White ? (piece >= 'A' && piece <= 'Z') : (piece >= 'a' && piece <= 'z');
            if (!mine) continue;
            posn from(r, c);
            targets.clear();
            b.pseudoMoves(from, targets);
            for (const posn& to : targets) {
                bool promotes = (piece == 'P' || piece == 'p') && (to.getRow() == 0 || to.getRow() == 7);
                for (char promo : std::string(promotes ? "qrbn" : "q")) {
                    if (!b.tryMove(from, to, promo)) continue;
                    nodes += fastPerft(b, depth - 1);
                    b.revert();
                }
            }
        }
    }
    return nodes;
}

int main() {
    std::cout << "Fast interface\n";
    {
        Board b;
        std::string start = b.toFEN();
        check("tryMove plays a legal move and revert takes it back",
              b.tryMove(posn("e2"), posn("e4")) && b.sideToMove() == Color::Black && b.revert() && b.toFEN() == start);
        b.passMove();
        check("passMove gives the move to the other side", b.sideToMove() == Color::Black && b.pieceAt(6, 4) == 'P');
        check("revert takes back a pass", b.revert() && b.toFEN() == start);
        Board pinned;
        pinned.loadFEN("4r1k1/8/8/8/8/8/4B3/4K3 w - - 0 1");
        std::string fen = pinned.toFEN();
        check("tryMove refuses a move that exposes the king, and changes nothing",
              !pinned.tryMove(posn("e2"), posn("d3")) && pinned.toFEN() == fen && !pinned.revert());
        check("tryMove does not touch result()", pinned.tryMove(posn("e1"), posn("d1")) &&
              pinned.result() == GameResult::InProgress);
    }

    std::cout << "Games\n";
    {
        Board b;
        check("Fool's mate ends in checkmate", play(b, "f2f3 e7e5 g2g4 d8h4") && b.result() == GameResult::BlackWins);
    }
    {
        Board b;
        check("Scholar's mate ends in checkmate",
              play(b, "e2e4 e7e5 d1h5 b8c6 f1c4 g8f6 h5f7") && b.result() == GameResult::WhiteWins);
    }
    {
        Board b;
        check("Sam Loyd's 10-move stalemate is a draw",
              play(b, "e2e3 a7a5 d1h5 a8a6 h5a5 h7h5 h2h4 a6h6 a5c7 f7f6 c7d7 e8f7 d7b7 d8d3 b7b8 d3h7 b8c8 f7g6 c8e6") &&
              b.result() == GameResult::Draw);
    }
    {
        Board b;
        play(b, "g1f3 g8f6 f3g1 f6g8");
        check("position seen twice is not yet a draw", b.result() == GameResult::InProgress);
        play(b, "g1f3 g8f6 f3g1 f6g8");
        check("position seen three times is a draw", b.result() == GameResult::Draw);
    }

    std::cout << "Rules\n";
    {
        Board b;
        check("kingside castling moves king and rook",
              play(b, "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 e1g1") && b.pieceAt(7, 6) == 'K' && b.pieceAt(7, 5) == 'R');
    }
    {
        Board b;
        check("queenside castling for both sides",
              play(b, "d2d4 d7d5 b1c3 b8c6 c1f4 c8f5 d1d2 d8d7 e1c1 e8c8") &&
              b.pieceAt(7, 2) == 'K' && b.pieceAt(7, 3) == 'R' && b.pieceAt(0, 2) == 'k' && b.pieceAt(0, 3) == 'r');
    }
    {
        Board b;
        play(b, "g2g4 b7b6 g4g5 c8b7 a2a3 b7h1 g1f3 a7a6 f1h3 a6a5");
        check("cannot castle after the rook was captured on h1", !b.move(posn("e1"), posn("g1")));
    }
    {
        Board b;
        play(b, "e2e4 f7f6 d1h5");
        check("in check: ignoring it is illegal, blocking is legal",
              !b.move(posn("a7"), posn("a6")) && b.move(posn("g7"), posn("g6")));
    }
    {
        Board b;
        check("en passant removes the passed pawn",
              play(b, "e2e4 a7a6 e4e5 d7d5 e5d6") && b.pieceAt(2, 3) == 'P' && b.pieceAt(3, 3) == ' ');
    }
    {
        Board b;
        play(b, "e2e4 a7a6 e4e5 d7d5 h2h3 h7h6");
        check("en passant expires after one move", !b.move(posn("e5"), posn("d6")));
    }
    {
        Board b;
        play(b, "e2e4 e7e5 d1h5");
        check("pinned pawn cannot move", !b.move(posn("f7"), posn("f6")));
    }
    {
        Board b;
        check("underpromotion to knight", play(b, "a2a4 b7b5 a4b5 a7a6 b5a6 c8b7 a6b7 b8c6 b7a8n") && b.pieceAt(0, 0) == 'N');
    }
    {
        Board b;
        play(b, "a2a4 b7b5 a4b5 a7a6 b5a6 c8b7 a6b7 b8c6");
        check("cannot promote to a king", !b.move(posn("b7"), posn("a8"), 'k'));
    }
    {
        Board b;
        play(b, "e2e4 e7e5");
        b.revert();
        b.revert();
        Board fresh;
        bool same = true;
        for (int r = 0; r < 8; r++)
            for (int c = 0; c < 8; c++)
                same = same && b.pieceAt(r, c) == fresh.pieceAt(r, c);
        check("undo restores the starting position", same && b.sideToMove() == Color::White && !b.revert());
    }

    std::cout << "Draws and FEN\n";
    {
        Board b;
        check("king vs king is a draw", b.loadFEN("8/8/4k3/8/8/3K4/8/8 w - - 0 1") && b.result() == GameResult::Draw);
        check("king + knight vs king is a draw", b.loadFEN("8/8/4k3/8/8/3KN3/8/8 w - - 0 1") && b.result() == GameResult::Draw);
        check("bishops all on one square color is a draw",
              b.loadFEN("8/8/4k3/4b3/8/3KB3/8/8 w - - 0 1") && b.result() == GameResult::Draw);
        check("bishops on both square colors can still mate",
              b.loadFEN("8/8/4k3/4b3/8/3K1B2/8/8 w - - 0 1") && b.result() == GameResult::InProgress);
        check("king + rook vs king is not a draw", b.loadFEN("8/8/4k3/8/8/3K4/8/R7 w - - 0 1") && b.result() == GameResult::InProgress);
        check("capturing the last pawn into K+N v K draws",
              b.loadFEN("8/8/4k3/8/8/3K4/4p3/6N1 w - - 0 1") && b.move(posn("g1"), posn("e2")) &&
              b.result() == GameResult::Draw);
        check("a position with the side not to move in check is rejected", !b.loadFEN("8/8/4k3/8/8/3KR3/8/8 w - - 0 1"));
        check("fifty-move rule", b.loadFEN("8/8/4k3/8/8/3K4/8/R7 w - - 99 80") && b.move(posn("a1"), posn("a2")) &&
              b.result() == GameResult::Draw);
    }
    {
        Board b;
        const std::string start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
        check("new board's FEN is the standard start", b.toFEN() == start);
        play(b, "e2e4 c7c5 e4e5 d7d5");
        check("FEN records en passant only when a capture is possible",
              b.toFEN() == "rnbqkbnr/pp2pppp/8/2ppP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3");
        Board copy;
        check("FEN round-trips", copy.loadFEN(b.toFEN()) && copy.toFEN() == b.toFEN() && copy.move(posn("e5"), posn("d6")));
        for (const char* bad : {"", "hello", "8/8/8/8/8/8/8/8 w - - 0 1", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1",
                                "rnbqkbnr/pppppppp/9/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "4k3/8/8/8/8/8/8/4K2r b - - 0 1"}) {
            Board bad_board;
            check(std::string("rejects bad FEN \"") + bad + "\"", !bad_board.loadFEN(bad) && bad_board.toFEN() == start);
        }
    }

    std::cout << "Perft (counts every legal move sequence; any rule bug changes the total)\n";
    // Expected totals are the published values from the Chess Programming Wiki ("Perft Results").
    struct PerftCase { const char* name; const char* fen; std::vector<long> expected; };
    const PerftCase cases[] = {
        {"start", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", {20, 400, 8902, 197281, 4865609}},
        {"kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", {48, 2039, 97862, 4085603}},
        {"position 3", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", {14, 191, 2812, 43238}},
        {"position 4", "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", {6, 264, 9467}},
        {"position 5", "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", {44, 1486, 62379}},
        {"position 6", "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10", {46, 2079, 89890}},
    };
    for (const PerftCase& pc : cases) {
        Board b;
        if (!b.loadFEN(pc.fen)) { check(std::string("load ") + pc.name, false); continue; }
        perftCheck(pc.name, b, pc.expected);
        // The fast interface must count exactly the same move trees, and leave the board as it was
        std::string before = b.toFEN();
        int deepest = static_cast<int>(pc.expected.size());
        long fast = fastPerft(b, deepest);
        check(std::string("fast interface agrees on ") + pc.name + " depth " + std::to_string(deepest),
              fast == pc.expected.back() && b.toFEN() == before);
    }

    std::cout << (failures ? "\nFAILED: " : "\nAll tests passed") << (failures ? std::to_string(failures) + " test(s)\n" : "\n");
    return failures ? 1 : 0;
}
