// The engine as a UCI program, the standard way chess programs talk to each
// other. With it the engine can be plugged into any chess GUI (Arena, Cute
// Chess, ...) or played against other engines to measure its strength.
//
//     python build_engine.py --uci      ->  native/build/chess_uci
//
// It speaks the usual subset: uci, isready, ucinewgame, position, go
// (movetime / wtime btime winc binc / depth / nodes / infinite), stop, quit,
// and two options: OwnBook (use the opening book; off by default) and
// TieMargin (choose at random among moves this close to the best, in
// centipawns - how the game's lower levels are made weaker).
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <random>
#include <sstream>
#include <string>
#include <thread>

#include "chess_capi.h"

namespace {

const char* START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

std::string squareName(int square) {
    return std::string{static_cast<char>('a' + square % 8), static_cast<char>('8' - square / 8)};
}

int squareIndex(const std::string& name) {
    if (name.size() != 2 || name[0] < 'a' || name[0] > 'h' || name[1] < '1' || name[1] > '8') return -1;
    return ('8' - name[1]) * 8 + (name[0] - 'a');
}

struct Uci {
    ce_game* game = ce_new();
    std::thread searching;
    bool ownBook = false;
    int tieMargin = 0;      // moves within this many centipawns of the best count as equal (weaker, more varied play)
    bool endless = false;   // the running search has no limit of its own ("go infinite")
    std::atomic<bool> running{false};   // true until the search thread has printed its move
    std::mt19937 random{std::random_device{}()};

    ~Uci() {
        // Leaving (quit, or the input ended): a search with a limit of its own is
        // allowed to finish and print its move, so "go depth 6" then "quit" from a
        // script still answers. Only an endless one has to be stopped.
        if (searching.joinable()) {
            if (endless) stopSearch();
            searching.join();
        }
        ce_free(game);
    }

    // Tell the running search to stop, until it has. (Asked once, the request
    // could arrive before the search has begun, and a search clears old
    // requests as it starts.)
    void stopSearch() {
        while (running.load()) {
            ce_stop(game);
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
    }

    // Stop a running search and wait for it to end
    void finish() {
        if (searching.joinable()) {
            stopSearch();
            searching.join();
        }
    }

    // position [startpos | fen <6 fields>] [moves e2e4 e7e5 ...]
    void position(std::istringstream& in) {
        finish();
        std::string word, fen;
        in >> word;
        if (word == "fen") {
            while (in >> word && word != "moves") fen += (fen.empty() ? "" : " ") + word;
        } else {
            fen = START;
            in >> word;  // "moves", if there are any
        }
        if (!ce_set_fen(game, fen.c_str())) {
            std::cout << "info string cannot read that position" << std::endl;
            return;
        }
        while (in >> word) {
            int from = squareIndex(word.substr(0, 2)), to = word.size() >= 4 ? squareIndex(word.substr(2, 2)) : -1;
            int promotion = word.size() >= 5 ? word[4] : 'q';
            if (from < 0 || to < 0 || !ce_move(game, from, to, promotion)) {
                std::cout << "info string illegal move " << word << std::endl;
                return;
            }
        }
    }

    // go ... : search in the background, then print "bestmove"
    void go(std::istringstream& in) {
        finish();
        ce_limits limits{};
        limits.max_depth = 64;
        limits.use_book = ownBook ? 1 : 0;
        limits.tie_margin = tieMargin;
        limits.seed = static_cast<unsigned>(random());
        long long whiteTime = -1, blackTime = -1, whiteInc = 0, blackInc = 0, moveTime = -1;
        int movesToGo = 0;
        bool infinite = false;
        std::string word;
        while (in >> word) {
            if (word == "movetime") in >> moveTime;
            else if (word == "wtime") in >> whiteTime;
            else if (word == "btime") in >> blackTime;
            else if (word == "winc") in >> whiteInc;
            else if (word == "binc") in >> blackInc;
            else if (word == "movestogo") in >> movesToGo;
            else if (word == "depth") in >> limits.max_depth;
            else if (word == "nodes") in >> limits.max_nodes;
            else if (word == "infinite") infinite = true;
        }
        if (moveTime > 0) {
            limits.time_ms = static_cast<int>(moveTime > 20 ? moveTime - 10 : moveTime);  // a little in hand
        } else if (!infinite) {
            // A game clock: spend a share of what is left, plus most of the increment
            bool white = ce_white_to_move(game);
            long long left = white ? whiteTime : blackTime, inc = white ? whiteInc : blackInc;
            if (left >= 0) {
                long long budget = left / (movesToGo > 0 ? movesToGo + 1 : 30) + inc * 3 / 4;
                if (budget > left - 50) budget = left - 50;
                limits.time_ms = static_cast<int>(budget < 10 ? 10 : budget);
            }
        }
        endless = infinite || (limits.time_ms == 0 && limits.max_nodes == 0 && limits.max_depth >= 64);
        running.store(true);
        searching = std::thread([this, limits] {
            ce_search_result found{};
            ce_search(game, &limits, &found);
            running.store(false);
            // The score is from White's side; UCI wants it from the side to move
            int score = ce_white_to_move(game) ? found.score : -found.score;
            std::cout << "info depth " << found.depth << " score cp " << score << " nodes " << found.nodes
                      << " time " << found.time_ms << std::endl;
            if (found.from < 0) {
                std::cout << "bestmove 0000" << std::endl;
                return;
            }
            std::string move = squareName(found.from) + squareName(found.to);
            if (found.promotion) move += static_cast<char>(found.promotion);
            std::cout << "bestmove " << move << std::endl;
        });
    }

    void run() {
        std::string line;
        while (std::getline(std::cin, line)) {
            std::istringstream in(line);
            std::string command;
            in >> command;
            if (command == "uci") {
                std::cout << "id name hivle chess\nid author hivle\n"
                          << "option name OwnBook type check default false\n"
                          << "option name TieMargin type spin default 0 min 0 max 1000\nuciok" << std::endl;
            } else if (command == "isready") {
                std::cout << "readyok" << std::endl;
            } else if (command == "setoption") {
                std::string word, name, value;
                in >> word >> name >> word >> value;  // name <Name> value <Value>
                if (name == "OwnBook") ownBook = value == "true";
                else if (name == "TieMargin") tieMargin = std::atoi(value.c_str());
            } else if (command == "ucinewgame") {
                finish();
                ce_set_fen(game, START);
            } else if (command == "position") {
                position(in);
            } else if (command == "go") {
                go(in);
            } else if (command == "stop") {
                finish();
            } else if (command == "quit") {
                break;
            }
        }
    }
};

}  // namespace

int main() {
    std::setvbuf(stdout, nullptr, _IOLBF, 0);
    Uci uci;
    uci.run();
    return 0;
}
