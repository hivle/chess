#!/usr/bin/env python3
"""Measure the C++ AI against the Python AI: speed and a match.

    python bench_ai.py speed                 # positions searched per second, both AIs
    python bench_ai.py match                 # C++ Hard vs Python Hard, 10 games
    python bench_ai.py match --games 20 --cpp-ms 250 --python-depth 3 --seed 1
    python bench_ai.py match --cpp-depth 2     # C++ Easy vs Python Hard

Needs the engine library (python build_engine.py). Results are printed; a
match also prints every game's moves so it can be replayed.
"""
import argparse
import random
import sys
import time

import ai
import game
from game import Board

# A few ordinary positions: opening, middlegames, an endgame
POSITIONS = [
    ("start", []),
    ("italian", ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'f8c5', 'c2c3', 'g8f6', 'd2d3', 'd7d6']),
    ("sicilian", ['e2e4', 'c7c5', 'g1f3', 'd7d6', 'd2d4', 'c5d4', 'f3d4', 'g8f6', 'b1c3', 'a7a6',
                  'c1e3', 'e7e5', 'd4b3', 'c8e6']),
    ("queens gambit", ['d2d4', 'd7d5', 'c2c4', 'e7e6', 'b1c3', 'g8f6', 'c1g5', 'f8e7', 'e2e3', 'e8g8',
                       'g1f3', 'b8d7', 'a1c1', 'c7c6']),
]


def setup(moves) -> Board:
    b = Board()
    for m in moves:
        assert b.move(m[:2], m[2:4]), m
    return b


def count_python_nodes(board: Board, depth: int) -> int:
    """Positions the Python search visits (calls to minimax + quiesce)."""
    counts = [0]
    real_minimax, real_quiesce = ai.minimax, ai.quiesce

    def minimax(*a, **k):
        counts[0] += 1
        return real_minimax(*a, **k)

    def quiesce(*a, **k):
        counts[0] += 1
        return real_quiesce(*a, **k)

    ai.minimax, ai.quiesce = minimax, quiesce
    try:
        ai.python_best_move(board, depth, randomize=False)
    finally:
        ai.minimax, ai.quiesce = real_minimax, real_quiesce
    return counts[0]


def speed(python_depth: int, cpp_ms: int):
    print(f"{'position':14} | {'Python AI (depth ' + str(python_depth) + ')':^34} | {'C++ AI (' + str(cpp_ms) + ' ms)':^40}")
    print(f"{'':14} | {'positions':>10} {'seconds':>8} {'per sec':>12} | {'positions':>10} {'depth':>6} {'per sec':>12}")
    totals = [0, 0.0, 0, 0.0]
    for name, moves in POSITIONS:
        board = setup(moves)
        nodes = count_python_nodes(board, python_depth)
        started = time.perf_counter()
        ai.python_best_move(board, python_depth, randomize=False)  # timed without the counters
        py_time = time.perf_counter() - started

        found = ai.native_game(board).search(time_ms=cpp_ms)
        cpp_time = max(found.time_ms, 1) / 1000
        print(f"{name:14} | {nodes:>10,} {py_time:>8.2f} {nodes / py_time:>12,.0f} | "
              f"{found.nodes:>10,} {found.depth:>6} {found.nodes / cpp_time:>12,.0f}")
        totals[0] += nodes; totals[1] += py_time; totals[2] += found.nodes; totals[3] += cpp_time
    py_nps, cpp_nps = totals[0] / totals[1], totals[2] / totals[3]
    print(f"\nPython AI: {py_nps:,.0f} positions/second.  C++ AI: {cpp_nps:,.0f} positions/second "
          f"({cpp_nps / py_nps:.0f}x).")


def play_game(cpp_white: bool, cpp_ms: int, cpp_depth: int, python_depth: int, rng: random.Random, max_plies: int):
    """One game. Returns (result from the C++ AI's side: 1 / 0.5 / 0, reason, board)."""
    board = Board()
    for _ in range(4):  # two random moves each, so the games differ
        board.move(*rng.choice(board.legalMoves()))
    while True:
        white = board.state["whiteTurn"]
        if board.isMate(white):
            return (0.0 if white == cpp_white else 1.0), "checkmate", board
        if board.isDraw(white):
            return 0.5, "draw", board
        if len(board.moveLog) >= max_plies:
            return 0.5, f"stopped after {max_plies} half-moves", board
        if white == cpp_white:
            found = ai.native_game(board).search(time_ms=cpp_ms, max_depth=cpp_depth or 64,
                                                 seed=rng.getrandbits(32), tie_margin=3)
            board.move(game._squareName(found.start), game._squareName(found.end),
                       promotion=found.promotion_letter)
        else:
            random.seed(rng.getrandbits(32))
            board.move(*ai.python_best_move(board, python_depth, randomize=True))


def match(games: int, cpp_ms: int, cpp_depth: int, python_depth: int, seed: int, max_plies: int):
    rng = random.Random(seed)
    score = wins = draws = losses = 0
    limit = f"depth {cpp_depth}" if cpp_depth else f"{cpp_ms} ms per move"
    print(f"C++ AI ({limit}) vs Python AI (depth {python_depth}), {games} games, seed {seed}")
    for n in range(games):
        cpp_white = n % 2 == 0
        started = time.perf_counter()
        result, reason, board = play_game(cpp_white, cpp_ms, cpp_depth, python_depth, rng, max_plies)
        score += result
        wins += result == 1; draws += result == 0.5; losses += result == 0
        outcome = {1: "C++ wins", 0.5: "draw", 0: "Python wins"}[result]
        print(f"game {n + 1:>2}: C++ plays {'White' if cpp_white else 'Black'} - {outcome} ({reason}, "
              f"{(len(board.moveLog) + 1) // 2} moves, {time.perf_counter() - started:.0f}s)", flush=True)
        print(f"         {board.moveText()}", flush=True)
    print(f"\nResult: C++ AI {score:g} - {games - score:g} Python AI   "
          f"(+{wins} ={draws} -{losses})")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('what', choices=['speed', 'match'])
    parser.add_argument('--games', type=int, default=10)
    parser.add_argument('--cpp-ms', type=int, default=1000, help="C++ thinking time per move")
    parser.add_argument('--cpp-depth', type=int, default=0,
                        help="search this many half-moves instead of using a time limit (2 = Easy, 4 = Medium)")
    parser.add_argument('--python-depth', type=int, default=3, help="Python search depth (3 = its Hard)")
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--max-plies', type=int, default=240)
    args = parser.parse_args()
    if game.backend() != 'native':
        sys.exit("The C++ engine isn't available - build it first: python build_engine.py")
    if args.what == 'speed':
        speed(args.python_depth, args.cpp_ms)
    else:
        match(args.games, 0 if args.cpp_depth else args.cpp_ms, args.cpp_depth, args.python_depth,
              args.seed, args.max_plies)
