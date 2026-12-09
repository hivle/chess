"""Game review: grade every move of a game, like chess.com's Game Review.

For each move, the AI searches the position before it to find the best move
and its score, then scores the move that was actually played the same way the
search scores each candidate (one level shallower). The difference, measured
as lost winning chances, gives the move its label and an accuracy score.

The win% and accuracy formulas are the ones lichess publishes.
"""
import math
from dataclasses import dataclass
import game
import ai
from game import Board

REVIEW_DEPTH = 2         # Python AI: 2 half-moves + capture search, ~0.1-0.2s per move
NATIVE_REVIEW_DEPTH = 5  # C++ engine: 5 half-moves in about the same time


def default_depth() -> int:
    return NATIVE_REVIEW_DEPTH if game.backend() == 'native' else REVIEW_DEPTH

# (label, most winning-chance % the move may lose), best first.
# "Best" means the engine's own choice (or no measurable loss).
LABELS = [("Best", 0.5), ("Excellent", 2), ("Good", 5),
          ("Inaccuracy", 10), ("Mistake", 15), ("Blunder", 101)]

# Colours close to chess.com's
COLOURS = {
    "Best": (129, 182, 76), "Excellent": (129, 182, 76), "Good": (149, 183, 118),
    "Inaccuracy": (247, 192, 69), "Mistake": (229, 143, 42), "Blunder": (202, 52, 49),
}

INF = float('inf')


@dataclass
class MoveReview:
    ply: int               # 0 = White's first move
    san: str               # the move played, e.g. 'Nf3'
    label: str             # Best / Excellent / Good / Inaccuracy / Mistake / Blunder
    evalBefore: float      # centipawns, White's view, before the move (best play)
    evalAfter: float       # centipawns, White's view, after the move played
    bestMove: tuple | None  # (start, end) the engine preferred
    bestSan: str           # it in notation, e.g. 'Bxf7'
    drop: float            # winning chance the mover gave away, in %
    accuracy: float        # 0-100 for this move

    @property
    def white(self) -> bool:
        return self.ply % 2 == 0


def win_percent(cp: float) -> float:
    """White's chance of winning (0-100) for an evaluation in centipawns."""
    cp = max(-10000, min(10000, cp))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def move_accuracy(drop: float) -> float:
    """Accuracy of one move (0-100) from the winning chance it lost."""
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * drop) - 3.1669))


def classify(drop: float, playedBest: bool) -> str:
    if playedBest:
        return "Best"
    for label, limit in LABELS:
        if drop < limit:
            return label
    return "Blunder"


def _grade(board: Board, ply: int, move, bestScore, best, playedScore) -> MoveReview:
    """Turn the two search results for one move into its review."""
    start, end, promotion = move
    white = board.state["whiteTurn"]
    san = board.notation(start, end, promotion)
    bestSan = board.notation(best[0], best[1], getattr(best, 'promotion', 'Q')) if best else ''
    # Winning chances from the mover's point of view, before and after
    before = win_percent(bestScore) if white else 100 - win_percent(bestScore)
    now = win_percent(playedScore) if white else 100 - win_percent(playedScore)
    drop = max(0.0, before - now)
    playedBest = (best is not None and tuple(best) == (start, end)) or drop < LABELS[0][1]
    return MoveReview(ply, san, classify(drop, playedBest), bestScore, playedScore,
                      best, bestSan, drop, move_accuracy(drop))


def iter_review(moves, depth: int | None = None):
    """Grade the moves one at a time, yielding each MoveReview as it's done.
    Lets a caller do a little work per frame (the web version can't use
    background threads). depth: half-moves searched (default: default_depth())."""
    depth = default_depth() if depth is None else depth
    board = Board()
    engine = ai.native_game(board)  # follows the game move by move, so it knows its history
    for ply, (start, end, promotion) in enumerate(moves):
        bestScore, best = ai.analyse(board, depth, engine)

        after = board.copy()
        after.move(start, end, False, promotion)
        if engine is not None and not engine.move(ai.engine_native.square_index(start),
                                                  ai.engine_native.square_index(end), promotion):
            engine = None  # the engine won't play it (shouldn't happen): finish with the Python AI
        playedScore, _ = ai.analyse(after, depth - 1, engine)

        yield _grade(board, ply, (start, end, promotion), bestScore, best, playedScore)
        board.move(start, end, False, promotion)


def iter_review_remote(moves, ask, depth: int = NATIVE_REVIEW_DEPTH):
    """iter_review for an engine that answers later (the browser's Web Worker).

    ask(movesSoFar, fen, depth) starts a search and returns a function that
    gives None until the answer is there, then (score, best move or None).
    Yields None while waiting and a MoveReview for each graded move. If the
    engine fails (the function raises), the rest is graded by the Python AI.
    """
    board = Board()
    remote = True

    def analyse(position: Board, played, d):
        nonlocal remote
        if remote:
            try:
                answer = ask(played, position.toFEN(), d)
                result = answer()
                while result is None:
                    yield None
                    result = answer()
                return result
            except Exception:
                remote = False
        return ai.analyse(position, min(d, REVIEW_DEPTH))

    for ply, move in enumerate(moves):
        start, end, promotion = move
        bestScore, best = yield from analyse(board, moves[:ply], depth)
        after = board.copy()
        after.move(start, end, False, promotion)
        playedScore, _ = yield from analyse(after, moves[:ply + 1], depth - 1)
        yield _grade(board, ply, move, bestScore, best, playedScore)
        board.move(start, end, False, promotion)


def review_moves(moves, depth: int | None = None, on_progress=None, should_stop=None) -> list[MoveReview]:
    """Grade each move of a game played from the starting position.

    moves: list of (start, end, promotion), e.g. from Board.moveLog.
    on_progress(done, total, review): called after each move is graded.
    should_stop(): return True to abandon the review early.
    """
    reviews = []
    for review in iter_review(moves, depth):
        if should_stop and should_stop():
            break
        reviews.append(review)
        if on_progress:
            on_progress(len(reviews), len(moves), review)
    return reviews


def accuracy(reviews: list[MoveReview], white: bool) -> float | None:
    """Average accuracy (0-100) of one side's moves, or None if it made none."""
    scores = [r.accuracy for r in reviews if r.white == white]
    return sum(scores) / len(scores) if scores else None


def summary(reviews: list[MoveReview]) -> dict[str, tuple[int, int]]:
    """How many moves each side made of each label: {label: (white, black)}."""
    counts = {label: [0, 0] for label, _ in LABELS}
    for r in reviews:
        counts[r.label][0 if r.white else 1] += 1
    return {label: tuple(c) for label, c in counts.items()}


def eval_text(cp: float) -> str:
    """Short evaluation, e.g. '0.4', '-1.2' (positive = White better), or 'Mate'."""
    if abs(cp) >= 90000:
        return "Mate" if cp > 0 else "-Mate"
    return f"{cp / 100:.1f}"
