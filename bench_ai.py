#!/usr/bin/env python3
"""Measure the AI: its speed, and matches between two difficulty levels.

    python bench_ai.py speed                 # positions searched per second
    python bench_ai.py speed --ms 250
    python bench_ai.py match                 # level 8 vs level 5, 10 games
    python bench_ai.py match --games 20 --a 6 --b 3 --seed 1

Results are printed; a match also prints every game's moves so it can be
replayed.
"""
import argparse
import random
import sys
import time

import ai
import game
from game import Board

# A few ordinary positions: opening, middlegames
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


def speed(ms: int):
    print(f"{'position':14} | {'positions':>12} {'depth':>6} {'per second':>12}   ({ms} ms each)")
    nodes = seconds = 0
    for name, moves in POSITIONS:
        found = ai.engine_game(setup(moves)).search(time_ms=ms)
        took = max(found.time_ms, 1) / 1000
        print(f"{name:14} | {found.nodes:>12,} {found.depth:>6} {found.nodes / took:>12,.0f}")
        nodes += found.nodes
        seconds += took
    print(f"\n{nodes / seconds:,.0f} positions per second.")


def play_game(a_white: bool, a: int, b: int, rng: random.Random, max_plies: int):
    """One game between dial levels a and b. Returns (result for a: 1 / 0.5 / 0, reason, board)."""
    board = Board()
    for _ in range(4):  # two random moves each, so the games differ
        board.move(*rng.choice(board.legalMoves()))
    while True:
        white = board.state["whiteTurn"]
        if board.isMate(white):
            return (0.0 if white == a_white else 1.0), "checkmate", board
        if board.isDraw(white):
            return 0.5, "draw", board
        if len(board.moveLog) >= max_plies:
            return 0.5, f"stopped after {max_plies} half-moves", board
        random.seed(rng.getrandbits(32))
        move = ai.best_move(board, level=a if white == a_white else b)
        board.move(move[0], move[1], promotion=move.promotion)


def match(games: int, a: int, b: int, seed: int, max_plies: int):
    rng = random.Random(seed)
    score = wins = draws = losses = 0
    print(f"Level {a} vs level {b}, {games} games, seed {seed}")
    for n in range(games):
        a_white = n % 2 == 0
        started = time.perf_counter()
        result, reason, board = play_game(a_white, a, b, rng, max_plies)
        score += result
        wins += result == 1; draws += result == 0.5; losses += result == 0
        outcome = {1: f"level {a} wins", 0.5: "draw", 0: f"level {b} wins"}[result]
        print(f"game {n + 1:>2}: level {a} plays {'White' if a_white else 'Black'} - {outcome} ({reason}, "
              f"{(len(board.moveLog) + 1) // 2} moves, {time.perf_counter() - started:.0f}s)", flush=True)
        print(f"         {board.moveText()}", flush=True)
    print(f"\nResult: level {a} {score:g} - {games - score:g} level {b}   (+{wins} ={draws} -{losses})")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('what', choices=['speed', 'match'])
    parser.add_argument('--ms', type=int, default=1000, help="speed: thinking time per position")
    parser.add_argument('--games', type=int, default=10)
    parser.add_argument('--a', type=int, default=8, help="match: first level (1-10)")
    parser.add_argument('--b', type=int, default=5, help="match: second level (1-10)")
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--max-plies', type=int, default=240)
    args = parser.parse_args()
    if not game.engine.available():
        sys.exit(game.engine.load_error())
    if args.what == 'speed':
        speed(args.ms)
    else:
        match(args.games, args.a, args.b, args.seed, args.max_plies)
