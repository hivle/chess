"""The computer player.

All the thinking is done by the C++ engine's search (native/search.cc): this
module chooses its limits from the difficulty dial and translates between the
game's Board and the engine.

Scores are in centipawns (100 = one pawn) from White's side: positive is good
for White. Beyond +-90000 means a forced mate.
"""
import random
import game
from game import Board

engine = game.engine  # the C++ engine: a compiled library on the desktop, WebAssembly in the browser

# The difficulty dial: levels 1 (weakest) to 10.
#   limits: for the engine's search. max_depth = half-moves looked ahead,
#     time_ms = thinking time per move, tie_margin = moves within this many
#     centipawns of the best count as equally good and one is picked at
#     random - a big margin makes the low levels slip up.
#     use_book = in a known opening, play from the engine's opening book
#     (native/openings.txt) instead of working the move out. The two weakest
#     levels don't know any openings.
#   tier: the older three-step setting (1 Easy, 2 Medium, 3 Hard) the level
#     belongs to; saved games and the command-line game still use it.
LEVELS = {
    1:  dict(name='Easy',   tier=1, limits=dict(max_depth=1, tie_margin=200)),
    2:  dict(name='Easy',   tier=1, limits=dict(max_depth=1, tie_margin=60)),
    3:  dict(name='Easy',   tier=1, limits=dict(max_depth=2, tie_margin=30, use_book=True)),
    4:  dict(name='Medium', tier=2, limits=dict(max_depth=3, tie_margin=15, use_book=True)),
    5:  dict(name='Medium', tier=2, limits=dict(max_depth=4, tie_margin=10, use_book=True)),
    6:  dict(name='Medium', tier=2, limits=dict(max_depth=64, time_ms=200, tie_margin=5, use_book=True)),
    7:  dict(name='Hard',   tier=3, limits=dict(max_depth=64, time_ms=500, tie_margin=3, use_book=True)),
    8:  dict(name='Hard',   tier=3, limits=dict(max_depth=64, time_ms=1000, tie_margin=3, use_book=True)),
    9:  dict(name='Hard',   tier=3, limits=dict(max_depth=64, time_ms=2000, tie_margin=3, use_book=True)),
    10: dict(name='Hard',   tier=3, limits=dict(max_depth=64, time_ms=4000, tie_margin=3, use_book=True)),
}
MIN_LEVEL, MAX_LEVEL, DEFAULT_LEVEL = 1, 10, 4
# The three old settings (Easy / Medium / Hard = 1 / 2 / 3) as dial levels
LEVEL_FOR_DEPTH = {1: 2, 2: 5, 3: 8}


def level_name(level: int) -> str:
    """'Easy', 'Medium' or 'Hard' for a dial level."""
    return LEVELS[max(MIN_LEVEL, min(MAX_LEVEL, level))]['name']


def level_limits(level: int) -> dict:
    """The engine's search limits for a dial level."""
    return dict(LEVELS[max(MIN_LEVEL, min(MAX_LEVEL, level))]['limits'])


class AIMove(tuple):
    """A (start, end) move that also remembers the promotion piece the AI
    chose ('Q' unless it wants a knight, rook or bishop)."""
    promotion = 'Q'

    def __new__(cls, start, end, promotion='Q'):
        move = super().__new__(cls, (start, end))
        move.promotion = promotion
        return move

# Piece values for evaluation


def engine_game(board: Board, moves=None):
    """The position as an engine game, or None if the engine can't load it
    (for example a position without both kings).

    moves: the game so far as (start, end, promotion) from the normal starting
    position (default: board.moveLog). When replaying them reaches this exact
    position, the engine knows the game's history and so sees repetition draws;
    otherwise it is just given the position.
    """
    if moves is None:
        moves = [(s, e, promo) for s, e, _, promo in board.moveLog]
    cells = ''.join(' ' if c in ('0', 'X') else c for row in board.board for c in row)
    if moves:
        g = engine.Game()
        if all(g.move(engine.square_index(s), engine.square_index(e), promo)
               for s, e, promo in moves) \
                and g.board() == cells and g.white_to_move() == board.state["whiteTurn"]:
            return g
    g = engine.Game()
    return g if g.set_fen(board.toFEN()) else None


def _move(found) -> AIMove | None:
    if not found.found:
        return None
    return AIMove(engine.square_name(found.start), engine.square_name(found.end), found.promotion_letter)


def best_move(board: Board, depth: int = 3, randomize: bool = True,
              moves=None, level: int | None = None) -> AIMove | None:
    """Find the best move for the side to move.

    Args:
        board: Current board state.
        level: Difficulty on the dial, 1-10 (see LEVELS). When given, `depth`
            is ignored.
        depth: The older three-step difficulty: 1 = Easy, 2 = Medium, 3 = Hard
            (dial levels 2, 5 and 8).
        randomize: pick randomly among equally good moves, for variety.
        moves: the game so far as (start, end, promotion), so the engine knows
            about repetitions. Defaults to board.moveLog; pass it when
            searching a Board.copy(), which has none.

    Returns:
        An AIMove - a (start, end) tuple whose .promotion says which piece a
        promoting pawn becomes - or None if there is no legal move.
    """
    g = engine_game(board, moves)
    if g is None:
        return None
    if level is None:
        level = LEVEL_FOR_DEPTH.get(depth, MAX_LEVEL if depth > 3 else MIN_LEVEL)
    limits = level_limits(level)
    if not randomize:
        limits['tie_margin'] = 0
    return _move(g.search(seed=random.getrandbits(32) if randomize else 0, **limits))


def analyse(board: Board, depth: int, position=None) -> tuple[int, AIMove | None]:
    """(score, best move) for the position, searched `depth` half-moves deep.
    The score is in centipawns from White's side; the move is None when the
    game is over. position: an engine game already set to this position (see
    engine_game), to save setting one up."""
    g = position if position is not None else engine_game(board)
    if g is None:
        return 0, None
    found = g.search(max_depth=max(1, depth))
    return found.score, _move(found)


def opening_name(board: Board) -> str:
    """The name of the opening the game has followed, from the engine's
    opening book: 'Sicilian Defence, Najdorf'. '' if it isn't a known one."""
    g = engine_game(board)
    return g.opening() if g is not None else ''


def evaluate(board: Board) -> int:
    """The engine's judgement of the position as it stands, without looking
    ahead: material, piece placement, pawn structure and king safety.
    0 for a position the engine can't load."""
    g = engine_game(board, moves=[])
    return g.evaluate() if g is not None else 0


def accepts_draw(board: Board, ai_is_white: bool) -> bool:
    """Whether the AI accepts a draw offer: yes if it's clearly worse, or if it
    is about level and the game has gone on a while (20+ moves each)."""
    score, _ = analyse(board, 2)
    mine = score if ai_is_white else -score
    return mine <= -50 or (mine <= 50 and len(board.moveLog) >= 40)
