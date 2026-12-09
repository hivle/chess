#!/usr/bin/env python3
"""Estimate the engine's Elo rating by playing a rated opponent.

The opponent is any UCI engine that can limit itself to a chosen rating with
the standard UCI_LimitStrength / UCI_Elo options (Stockfish can). It is only
a measuring stick: it is not part of this project, you point at a copy on
your own machine.

    python build_engine.py --uci
    python bench_elo.py --opponent /path/to/stockfish
    python bench_elo.py --opponent /path/to/stockfish --elos 1600 1800 2000 --games 40 --movetime 200
    python bench_elo.py --opponent /path/to/stockfish --go "nodes 5000" --set TieMargin=20   # a level's settings

Every game starts from a short opening out of the opening book, and each
opening is played twice, once with each colour. The rating that best explains
all the results is printed at the end, with its margin of error. Treat it as
a rough figure: the opponent's ratings were calibrated at slower time limits
than these quick games.
"""
import argparse
import concurrent.futures
import math
import os
import random
import subprocess
import sys

import build_engine
import make_book
from game import Board


class Engine:
    """A UCI engine running as a separate program."""

    def __init__(self, path: str, options: dict | None = None):
        self.process = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, bufsize=1)
        self.send('uci')
        self.wait_for('uciok')
        for name, value in (options or {}).items():
            self.send(f'setoption name {name} value {value}')
        self.send('isready')
        self.wait_for('readyok')

    def send(self, line: str):
        self.process.stdin.write(line + '\n')
        self.process.stdin.flush()

    def wait_for(self, start: str) -> str:
        while True:
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError("the engine stopped answering")
            if line.startswith(start):
                return line.strip()

    def new_game(self):
        self.send('ucinewgame')
        self.send('isready')
        self.wait_for('readyok')

    def best_move(self, moves: list[str], go: str) -> str:
        self.send('position startpos' + (' moves ' + ' '.join(moves) if moves else ''))
        self.send(f'go {go}')
        return self.wait_for('bestmove').split()[1]

    def quit(self):
        try:
            self.send('quit')
            self.process.wait(timeout=5)
        except Exception:
            self.process.kill()


def play_game(mine: Engine, other: Engine, mine_white: bool, opening: list[str], go: dict, max_plies: int):
    """One game. Returns (score for our engine: 1 / 0.5 / 0, how it ended)."""
    board = Board()
    moves = []
    for move in opening:
        board.move(move[:2], move[2:4])
        moves.append(move)
    mine.new_game()
    other.new_game()
    while True:
        white = board.state["whiteTurn"]
        if board.isMate(white):
            return (0.0 if white == mine_white else 1.0), "checkmate"
        if board.isDraw(white):
            return 0.5, "draw"
        if len(moves) >= max_plies:
            return 0.5, "too long"
        engine = mine if white == mine_white else other
        move = engine.best_move(moves, go[engine])
        promotion = move[4].upper() if len(move) > 4 else 'Q'
        if not board.move(move[:2], move[2:4], promotion=promotion):
            # An illegal move loses (it would be a bug worth knowing about)
            return (0.0 if engine is mine else 1.0), f"illegal move {move} by {'us' if engine is mine else 'them'}"
        moves.append(move)


def play_pair(args, elo: int, opening: list[str]):
    """The same opening twice, once with each colour, against the opponent at `elo`."""
    mine = Engine(args.engine, dict(pair.split('=', 1) for pair in args.set))
    if args.opponent_rating:   # an opponent with fixed settings and a rating already known
        other = Engine(args.opponent, dict(pair.split('=', 1) for pair in args.opponent_set))
    else:
        other = Engine(args.opponent, {'Threads': 1, 'Hash': 16, 'UCI_LimitStrength': 'true', 'UCI_Elo': elo})
    go = {mine: args.go or f'movetime {args.movetime}', other: args.opponent_go or f'movetime {args.movetime}'}
    try:
        return [play_game(mine, other, mine_white, opening, go, args.max_plies)
                for mine_white in (True, False)]
    finally:
        mine.quit()
        other.quit()


def expected(rating: float, opponent: float) -> float:
    return 1 / (1 + 10 ** ((opponent - rating) / 400))


def estimate(results: dict) -> tuple[float, float]:
    """The rating that best explains the results ({opponent rating: [scores]}),
    and its 95% margin of error."""
    low, high = 0.0, 4000.0
    for _ in range(60):   # find where the expected total score equals the real one
        mid = (low + high) / 2
        gap = sum(sum(scores) - len(scores) * expected(mid, elo) for elo, scores in results.items())
        low, high = (mid, high) if gap > 0 else (low, mid)
    rating = (low + high) / 2
    information = sum(len(scores) * expected(rating, elo) * (1 - expected(rating, elo))
                      for elo, scores in results.items()) * (math.log(10) / 400) ** 2
    return rating, (1.96 / math.sqrt(information) if information > 0 else float('inf'))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--opponent', required=True, help="a UCI engine with UCI_LimitStrength / UCI_Elo")
    parser.add_argument('--engine', default=os.path.join(build_engine.OUT_DIR, build_engine.uci_name()),
                        help="our engine as a UCI program (default: native/build/chess_uci)")
    parser.add_argument('--elos', type=int, nargs='+', default=[1400, 1600, 1800, 2000, 2200])
    parser.add_argument('--games', type=int, default=40, help="games against each rating (an even number)")
    parser.add_argument('--movetime', type=int, default=100, help="thinking time per move, milliseconds")
    parser.add_argument('--go', help='how our engine thinks instead, e.g. "nodes 5000" or "depth 3"')
    parser.add_argument('--set', action='append', default=[], metavar='NAME=VALUE',
                        help="a UCI option for our engine, e.g. TieMargin=30 (may be repeated)")
    parser.add_argument('--opponent-rating', type=int,
                        help="the opponent's rating, when it is not set through UCI_Elo (e.g. our own engine "
                             "at a setting measured earlier)")
    parser.add_argument('--opponent-go', help='how such an opponent thinks, e.g. "nodes 5000"')
    parser.add_argument('--opponent-set', action='append', default=[], metavar='NAME=VALUE')
    parser.add_argument('--workers', type=int, default=os.cpu_count() or 1, help="games played at once")
    parser.add_argument('--max-plies', type=int, default=300)
    parser.add_argument('--seed', type=int, default=1)
    args = parser.parse_args()
    if not os.path.isfile(args.engine):
        sys.exit(f"{args.engine} not found - build it first: python build_engine.py --uci")

    # Openings: the first six half-moves of lines from the opening book
    lines = sorted({tuple(s + e for s, e in moves[:6]) for _, moves in make_book.read_lines() if len(moves) >= 6})
    rng = random.Random(args.seed)
    if args.opponent_rating:
        args.elos = [args.opponent_rating]
    print(f"{args.games} games against each of {args.elos}, {args.movetime} ms per move, "
          f"{args.workers} at once, {len(lines)} openings")
    results = {}
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for elo in args.elos:
            openings = [list(rng.choice(lines)) for _ in range(args.games // 2)]
            games = [game for pair in pool.map(lambda opening: play_pair(args, elo, opening), openings) for game in pair]
            scores = [score for score, _ in games]
            results[elo] = scores
            odd = [how for _, how in games if how.startswith('illegal')]
            print(f"vs {elo}: {sum(scores):g} / {len(scores)}   "
                  f"(+{scores.count(1.0)} ={scores.count(0.5)} -{scores.count(0.0)})"
                  + (f"   {odd}" if odd else ""), flush=True)
    rating, margin = estimate(results)
    total = sum(len(s) for s in results.values())
    how = args.go or f"{args.movetime} ms per move"
    print(f"\nEstimated rating: {rating:.0f} +- {margin:.0f}  (95% margin, {total} games, {how}"
          + (f", {' '.join(args.set)}" if args.set else "") + ")")


if __name__ == '__main__':
    main()
