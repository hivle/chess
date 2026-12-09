"""The computer opponent.

best_move() and analyse() use the C++ engine's search when game.backend() is
'native' (iterative deepening with a time budget, transposition table, null
move pruning - see native/search.cc). Otherwise they use the pure-Python
minimax in this file, which is also what the browser version runs.
Both judge positions with the same evaluation: _fast_evaluate here was ported
to C++ number for number, and tests check they agree.
"""

import random
import game
from game import Board, WHITE, BLACK

engine_native = game.engine_native  # the C++ engine: ctypes on the desktop, WebAssembly in the browser

# The difficulty dial: levels 1 (weakest) to 10.
#   native: limits for the C++ search. max_depth = half-moves looked ahead,
#     time_ms = thinking time per move, tie_margin = moves within this many
#     centipawns (hundredths of a pawn) of the best count as equally good and
#     one is picked at random - a big margin makes the low levels slip up.
#   python: search depth for the Python AI (browser without the engine, or no library).
# For scale: in 10-game matches against the old Python Hard, level 3 (2 half-moves)
# scored 4.5-5.5, level 5 (4 half-moves) 9-1 and level 8 (1 second) 10-0.
LEVELS = {
    1:  dict(name='Easy',   python=1, native=dict(max_depth=1, tie_margin=200)),
    2:  dict(name='Easy',   python=1, native=dict(max_depth=1, tie_margin=60)),
    3:  dict(name='Easy',   python=1, native=dict(max_depth=2, tie_margin=30)),
    4:  dict(name='Medium', python=2, native=dict(max_depth=3, tie_margin=15)),
    5:  dict(name='Medium', python=2, native=dict(max_depth=4, tie_margin=10)),
    6:  dict(name='Medium', python=2, native=dict(max_depth=64, time_ms=200, tie_margin=5)),
    7:  dict(name='Hard',   python=3, native=dict(max_depth=64, time_ms=500, tie_margin=3)),
    8:  dict(name='Hard',   python=3, native=dict(max_depth=64, time_ms=1000, tie_margin=3)),
    9:  dict(name='Hard',   python=3, native=dict(max_depth=64, time_ms=2000, tie_margin=3)),
    10: dict(name='Hard',   python=3, native=dict(max_depth=64, time_ms=4000, tie_margin=3)),
}
MIN_LEVEL, MAX_LEVEL, DEFAULT_LEVEL = 1, 10, 4
# The three old settings (Easy / Medium / Hard = depth 1 / 2 / 3) as dial levels
LEVEL_FOR_DEPTH = {1: 2, 2: 5, 3: 8}
NATIVE_LEVELS = {depth: LEVELS[level]['native'] for depth, level in LEVEL_FOR_DEPTH.items()}


def level_name(level: int) -> str:
    """'Easy', 'Medium' or 'Hard' for a dial level."""
    return LEVELS[max(MIN_LEVEL, min(MAX_LEVEL, level))]['name']


def native_limits(level: int) -> dict:
    """The C++ search limits for a dial level."""
    return dict(LEVELS[max(MIN_LEVEL, min(MAX_LEVEL, level))]['native'])


class AIMove(tuple):
    """A (start, end) move that also remembers the promotion piece the AI
    chose ('Q' unless it wants a knight, rook or bishop)."""
    promotion = 'Q'

    def __new__(cls, start, end, promotion='Q'):
        move = super().__new__(cls, (start, end))
        move.promotion = promotion
        return move

# Piece values for evaluation
PIECE_VALUES = {
    'P': 100, 'N': 320, 'B': 330, 'R': 500, 'Q': 900, 'K': 0,
    'p': -100, 'n': -320, 'b': -330, 'r': -500, 'q': -900, 'k': 0,
    '0': 0, 'X': 0,
}

ABS_PIECE_VALUES = {
    'P': 100, 'N': 320, 'B': 330, 'R': 500, 'Q': 900, 'K': 0,
    'p': 100, 'n': 320, 'b': 330, 'r': 500, 'q': 900, 'k': 0,
}

# Piece-square tables: a bonus/penalty for each piece on each square, from
# White's side (first row = rank 8). Black uses them mirrored. These are the
# well-known "simplified evaluation function" tables by Tomasz Michniewski.
PST = {
    'P': [  0,  0,  0,  0,  0,  0,  0,  0,
           50, 50, 50, 50, 50, 50, 50, 50,
           10, 10, 20, 30, 30, 20, 10, 10,
            5,  5, 10, 25, 25, 10,  5,  5,
            0,  0,  0, 20, 20,  0,  0,  0,
            5, -5,-10,  0,  0,-10, -5,  5,
            5, 10, 10,-20,-20, 10, 10,  5,
            0,  0,  0,  0,  0,  0,  0,  0],
    'N': [-50,-40,-30,-30,-30,-30,-40,-50,
          -40,-20,  0,  0,  0,  0,-20,-40,
          -30,  0, 10, 15, 15, 10,  0,-30,
          -30,  5, 15, 20, 20, 15,  5,-30,
          -30,  0, 15, 20, 20, 15,  0,-30,
          -30,  5, 10, 15, 15, 10,  5,-30,
          -40,-20,  0,  5,  5,  0,-20,-40,
          -50,-40,-30,-30,-30,-30,-40,-50],
    'B': [-20,-10,-10,-10,-10,-10,-10,-20,
          -10,  0,  0,  0,  0,  0,  0,-10,
          -10,  0,  5, 10, 10,  5,  0,-10,
          -10,  5,  5, 10, 10,  5,  5,-10,
          -10,  0, 10, 10, 10, 10,  0,-10,
          -10, 10, 10, 10, 10, 10, 10,-10,
          -10,  5,  0,  0,  0,  0,  5,-10,
          -20,-10,-10,-10,-10,-10,-10,-20],
    'R': [  0,  0,  0,  0,  0,  0,  0,  0,
            5, 10, 10, 10, 10, 10, 10,  5,
           -5,  0,  0,  0,  0,  0,  0, -5,
           -5,  0,  0,  0,  0,  0,  0, -5,
           -5,  0,  0,  0,  0,  0,  0, -5,
           -5,  0,  0,  0,  0,  0,  0, -5,
           -5,  0,  0,  0,  0,  0,  0, -5,
            0,  0,  0,  5,  5,  0,  0,  0],
    'Q': [-20,-10,-10, -5, -5,-10,-10,-20,
          -10,  0,  0,  0,  0,  0,  0,-10,
          -10,  0,  5,  5,  5,  5,  0,-10,
           -5,  0,  5,  5,  5,  5,  0, -5,
            0,  0,  5,  5,  5,  5,  0, -5,
          -10,  5,  5,  5,  5,  5,  0,-10,
          -10,  0,  5,  0,  0,  0,  0,-10,
          -20,-10,-10, -5, -5,-10,-10,-20],
    # Middlegame king: stay castled behind pawns
    'K': [-30,-40,-40,-50,-50,-40,-40,-30,
          -30,-40,-40,-50,-50,-40,-40,-30,
          -30,-40,-40,-50,-50,-40,-40,-30,
          -30,-40,-40,-50,-50,-40,-40,-30,
          -20,-30,-30,-40,-40,-30,-30,-20,
          -10,-20,-20,-20,-20,-20,-20,-10,
           20, 20,  0,  0,  0,  0, 20, 20,
           20, 30, 10,  0,  0, 10, 30, 20],
}
# Endgame king: come to the centre and help
KING_END = [-50,-40,-30,-20,-20,-30,-40,-50,
            -30,-20,-10,  0,  0,-10,-20,-30,
            -30,-10, 20, 30, 30, 20,-10,-30,
            -30,-10, 30, 40, 40, 30,-10,-30,
            -30,-10, 30, 40, 40, 30,-10,-30,
            -30,-10, 20, 30, 30, 20,-10,-30,
            -30,-30,  0,  0,  0,  0,-30,-30,
            -50,-30,-30,-30,-30,-30,-30,-50]
# Endgame once the pieces (not pawns/kings) left are worth this or less in total
ENDGAME_MATERIAL = 2600
DOUBLED_PAWN = -15      # per extra pawn on a file
ISOLATED_PAWN = -12     # no friendly pawn on either neighbouring file
PASSED_PAWN = [0, 5, 10, 20, 35, 60, 100, 0]   # by ranks advanced; no enemy pawn can stop it
KING_SHIELD = 10        # own pawn right in front of the castled king (5 one rank further)


def evaluate(board: Board) -> float:
    """Evaluate the board position. Positive = white advantage, negative = black.
    Includes mate/draw checks; the search uses the cheaper _fast_evaluate."""
    if board.isMate(True): return -99999
    if board.isMate(False): return 99999
    if board.isDraw(True) or board.isDraw(False): return 0
    return _fast_evaluate(board)


def _fast_evaluate(board: Board) -> float:
    """Material, piece placement, pawn structure and king safety (no mate checks)."""
    score = 0
    others = 0          # pieces other than kings, to spot dead draws cheaply
    pieceMaterial = 0   # non-pawn, non-king material, to tell middlegame from endgame
    wPawns, bPawns = [], []
    wKing = bKing = None
    grid = board.board
    for r in range(8):
        row = grid[r]
        for c in range(8):
            piece = row[c]
            if piece == '0' or piece == 'X':
                continue
            if piece == 'K':
                wKing = (r, c); continue
            if piece == 'k':
                bKing = (r, c); continue
            others += 1
            white = piece.isupper()
            kind = piece.upper()
            # Tables are from White's side; Black reads the mirrored square
            place = PST[kind][r * 8 + c] if white else PST[kind][(7 - r) * 8 + c]
            score += PIECE_VALUES[piece] + (place if white else -place)
            if kind == 'P':
                (wPawns if white else bPawns).append((r, c))
            else:
                pieceMaterial += ABS_PIECE_VALUES[piece]

    # Neither side can mate (e.g. K+N v K): it's a draw whatever the material says
    if others <= 2 and board.insufficientMaterial():
        return 0

    endgame = pieceMaterial <= ENDGAME_MATERIAL
    kingTable = KING_END if endgame else PST['K']
    if wKing:
        score += kingTable[wKing[0] * 8 + wKing[1]]
    if bKing:
        score -= kingTable[(7 - bKing[0]) * 8 + bKing[1]]

    score += _pawnStructure(wPawns, bPawns, True) - _pawnStructure(bPawns, wPawns, False)

    # Pawn shield in front of a king still on its back rank (middlegame only)
    if not endgame:
        if wKing and wKing[0] == 7:
            score += _shield(grid, wKing[1], 6, 5, 'P')
        if bKing and bKing[0] == 0:
            score -= _shield(grid, bKing[1], 1, 2, 'p')
    return score


def _pawnStructure(own, enemy, white) -> int:
    """Doubled/isolated penalties and passed pawn bonuses for one side."""
    files = [0] * 8
    for _, c in own:
        files[c] += 1
    score = sum(DOUBLED_PAWN * (n - 1) for n in files if n > 1)
    for r, c in own:
        if not ((c > 0 and files[c - 1]) or (c < 7 and files[c + 1])):
            score += ISOLATED_PAWN
        # Passed: no enemy pawn ahead on this or a neighbouring file
        ahead = (lambda er: er < r) if white else (lambda er: er > r)
        if not any(abs(ec - c) <= 1 and ahead(er) for er, ec in enemy):
            score += PASSED_PAWN[(6 - r) if white else (r - 1)]
    return score


def _shield(grid, kc, near, far, pawn) -> int:
    score = 0
    for c in (kc - 1, kc, kc + 1):
        if 0 <= c < 8:
            if grid[near][c] == pawn:
                score += KING_SHIELD
            elif grid[far][c] == pawn:
                score += KING_SHIELD // 2
    return score


# How many captures deep the quiescence search may follow past the main search
QUIESCE_DEPTH = 3
# Score for capturing the king: means the previous move was illegal
KING_TAKEN = 90000


_KNIGHT = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]
_KING = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
_ROOK = [(-1, 0), (1, 0), (0, -1), (0, 1)]
_BISHOP = [(-1, -1), (-1, 1), (1, -1), (1, 1)]


def _captures(board: Board, whiteToMove: bool) -> list[tuple[int, str, str]]:
    """All capturing moves for one side as (sort_key, start, end), most valuable
    victim first, cheapest attacker first. Works on board indexes directly
    (row 0 = rank 8) because it runs at every quiescence node. May include
    illegal moves; those show up as a king capture on the next ply."""
    grid = board.board
    caps = []

    def add(r, c, tr, tc, p):
        victim = grid[tr][tc]
        value = KING_TAKEN if victim in ('K', 'k') else ABS_PIECE_VALUES.get(victim, 100)
        caps.append((value * 10 - ABS_PIECE_VALUES[p] // 100,
                     board.chessPos(r, c), board.chessPos(tr, tc)))

    def enemy(t):
        return t not in ('0', 'X') and t.isupper() != whiteToMove

    for r in range(8):
        for c in range(8):
            p = grid[r][c]
            if p in ('0', 'X') or p.isupper() != whiteToMove:
                continue
            kind = p.upper()
            if kind == 'P':
                tr = r - 1 if whiteToMove else r + 1
                if 0 <= tr < 8:
                    for tc in (c - 1, c + 1):
                        # 'X' is the en passant ghost square
                        if 0 <= tc < 8 and (enemy(grid[tr][tc]) or grid[tr][tc] == 'X'):
                            add(r, c, tr, tc, p)
            elif kind in ('N', 'K'):
                for dr, dc in (_KNIGHT if kind == 'N' else _KING):
                    tr, tc = r + dr, c + dc
                    if 0 <= tr < 8 and 0 <= tc < 8 and enemy(grid[tr][tc]):
                        add(r, c, tr, tc, p)
            else:
                dirs = _ROOK if kind == 'R' else _BISHOP if kind == 'B' else _ROOK + _BISHOP
                for dr, dc in dirs:
                    tr, tc = r + dr, c + dc
                    while 0 <= tr < 8 and 0 <= tc < 8 and grid[tr][tc] in ('0', 'X'):
                        tr, tc = tr + dr, tc + dc
                    if 0 <= tr < 8 and 0 <= tc < 8 and enemy(grid[tr][tc]):
                        add(r, c, tr, tc, p)
    caps.sort(reverse=True)
    return caps


def _in_check(board: Board, white: bool) -> bool:
    """Fast "is this side's king attacked?" - looks outward from the king along
    every line a piece could attack it from, instead of generating all the
    opponent's moves like Board.inCheck. Same answer, many times quicker."""
    grid = board.board
    king = 'K' if white else 'k'
    for r in range(8):
        if king in grid[r]:
            c = grid[r].index(king)
            break
    else:
        return False
    enemy = str.islower if white else str.isupper
    # Pawns: a black pawn attacks downward (to row+1), a white one upward
    pr = r - 1 if white else r + 1
    pawn = 'p' if white else 'P'
    if 0 <= pr < 8:
        for pc in (c - 1, c + 1):
            if 0 <= pc < 8 and grid[pr][pc] == pawn:
                return True
    knight, kingE = ('n', 'k') if white else ('N', 'K')
    for dr, dc in _KNIGHT:
        tr, tc = r + dr, c + dc
        if 0 <= tr < 8 and 0 <= tc < 8 and grid[tr][tc] == knight:
            return True
    for dr, dc in _KING:
        tr, tc = r + dr, c + dc
        if 0 <= tr < 8 and 0 <= tc < 8 and grid[tr][tc] == kingE:
            return True
    for dirs, sliders in ((_ROOK, 'RQ'), (_BISHOP, 'BQ')):
        for dr, dc in dirs:
            tr, tc = r + dr, c + dc
            while 0 <= tr < 8 and 0 <= tc < 8 and grid[tr][tc] in ('0', 'X'):
                tr, tc = tr + dr, tc + dc
            if 0 <= tr < 8 and 0 <= tc < 8:
                t = grid[tr][tc]
                if enemy(t) and t.upper() in sliders:
                    return True
    return False


def quiesce(board: Board, alpha: float, beta: float, qdepth: int = QUIESCE_DEPTH) -> float:
    """Keep searching captures until the position is quiet, so the AI doesn't
    stop mid-exchange (e.g. grab a pawn and miss that its queen is then taken)."""
    whiteToMove = board.state["whiteTurn"]
    caps = _captures(board, whiteToMove)
    if caps and caps[0][0] >= KING_TAKEN * 10 - 10:
        return KING_TAKEN if whiteToMove else -KING_TAKEN
    stand = _fast_evaluate(board)  # the side to move may also just not capture
    if qdepth == 0 or not caps:
        return stand
    if whiteToMove:
        if stand >= beta:
            return stand
        alpha = max(alpha, stand)
        best = stand
        for _, s, t in caps:
            temp = board.copy()
            temp.move(s, t, False)
            score = quiesce(temp, alpha, beta, qdepth - 1)
            best = max(best, score)
            alpha = max(alpha, score)
            if alpha >= beta:
                break
    else:
        if stand <= alpha:
            return stand
        beta = min(beta, stand)
        best = stand
        for _, s, t in caps:
            temp = board.copy()
            temp.move(s, t, False)
            score = quiesce(temp, alpha, beta, qdepth - 1)
            best = min(best, score)
            beta = min(beta, score)
            if alpha >= beta:
                break
    return best


def get_all_moves(board: Board, whiteToMove: bool) -> list[tuple[str, str]]:
    """Return all legal moves for the given side as (start, end) pairs."""
    clr = WHITE if whiteToMove else BLACK
    moves = []
    for r in range(8):
        for c in range(8):
            sq = board.chessPos(r, c)
            if board.colour(sq) == clr:
                empty, attacks = board.legal(sq)
                for target in attacks:
                    moves.append((sq, target))
                for target in empty:
                    moves.append((sq, target))
    return moves


def _order_moves(board: Board, moves: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Sort moves: captures of high-value pieces first (MVV-LVA)."""
    def score(move):
        target = board.board[board.listPos(move[1])[0]][board.listPos(move[1])[1]]
        return -ABS_PIECE_VALUES.get(target, 0)
    moves.sort(key=score)
    return moves


def _childScore(child: Board, depth: int, alpha: float, beta: float,
                maximizing: bool, seen: set | None, extensions: int = 2) -> float:
    """Score a position reached by one move. Repeating an earlier position, or
    reaching the fifty-move limit, scores as a draw (0): so the AI avoids
    repetitions when it's winning and steers into them when it's losing."""
    if seen is None:
        return minimax(child, depth - 1, alpha, beta, maximizing, extensions=extensions)[0]
    if child.state["repeatedMoves"] >= 100:
        return 0
    key = child.positionKey()
    if key in seen:
        return 0
    seen.add(key)  # positions on the current search path count too
    try:
        return minimax(child, depth - 1, alpha, beta, maximizing, seen=seen, extensions=extensions)[0]
    finally:
        seen.discard(key)


def minimax(board: Board, depth: int, alpha: float, beta: float, maximizing: bool,
            shuffle: bool = False, seen: set | None = None,
            extensions: int = 2) -> tuple[float, tuple[str, str] | None]:
    """Minimax with alpha-beta pruning.

    Returns (score, best_move) where best_move is (start, end) or None.
    shuffle=True randomises the order of equally good moves (used at the root
    so the AI doesn't play the same game every time).
    seen: position keys already reached in the game, for draw detection.
    extensions: how many more times the search may look one move further
        because the side to move is in check (capped, so long runs of
        checks can't make it search forever).
    """
    whiteToMove = board.state["whiteTurn"]

    if depth == 0:
        # Check extension: never stop while the side to move is in check -
        # otherwise a checkmate one move past the horizon goes unnoticed
        if extensions > 0 and _in_check(board, whiteToMove):
            depth, extensions = 1, extensions - 1
        else:
            return quiesce(board, alpha, beta), None

    # Mate score grows with remaining depth so mates closer to the root
    # (faster mates) outscore slower ones and the AI converts instead of shuffling
    mate = 99999 + depth

    moves = get_all_moves(board, whiteToMove)
    if shuffle:
        random.shuffle(moves)  # ties go to whichever comes first
    # Order moves for better alpha-beta pruning (stable sort keeps the shuffle among equals)
    if depth >= 2:
        _order_moves(board, moves)

    best = None
    bestScore = float('-inf') if maximizing else float('inf')
    for start, end in moves:
        temp = board.copy()
        temp.move(start, end, False)
        if _in_check(temp, whiteToMove):
            continue  # illegal: leaves own king in check
        score = _childScore(temp, depth, alpha, beta, not maximizing, seen, extensions)
        if (score > bestScore) if maximizing else (score < bestScore):
            bestScore, best = score, (start, end)
        if maximizing:
            alpha = max(alpha, score)
        else:
            beta = min(beta, score)
        if beta <= alpha:
            break

    if best is None:  # no legal move: checkmate or stalemate
        if _in_check(board, whiteToMove):
            return (-mate if whiteToMove else mate), None
        return 0, None
    return bestScore, best


def native_game(board: Board, moves=None):
    """The position as a C++ engine game, or None if the engine isn't in use
    or can't load it.

    moves: the game so far as (start, end, promotion) from the normal starting
    position (default: board.moveLog). When replaying them reaches this exact
    position, the engine knows the game's history and so sees repetition draws;
    otherwise it is just given the position.
    """
    if game.backend() != 'native' or engine_native is None:
        return None
    if moves is None:
        moves = [(s, e, promo) for s, e, _, promo in board.moveLog]
    cells = ''.join(' ' if c in ('0', 'X') else c for row in board.board for c in row)
    if moves:
        g = engine_native.Game()
        if all(g.move(engine_native.square_index(s), engine_native.square_index(e), promo)
               for s, e, promo in moves) \
                and g.board() == cells and g.white_to_move() == board.state["whiteTurn"]:
            return g
    g = engine_native.Game()
    return g if g.set_fen(board.toFEN()) else None


def best_move(board: Board, depth: int = 3, randomize: bool = True,
              history: list[str] | None = None, moves=None, level: int | None = None) -> tuple[str, str] | None:
    """Find the best move for the side to move.

    Args:
        board: Current board state.
        level: Difficulty on the dial, 1-10 (see LEVELS). When given, `depth`
            is ignored.
        depth: The older three-step difficulty: 1 = Easy, 2 = Medium, 3 = Hard.
            For the Python AI it is the number of half-moves searched; the C++
            engine maps it to dial levels 2, 5 and 8.
        randomize: pick randomly among equally good moves, for variety.
        history: (Python AI) position keys from the game so far
            (Board.positions), so the AI knows about repetitions. Defaults to
            board.positions; pass it when searching a Board.copy(), which has none.
        moves: (C++ engine) the game so far as (start, end, promotion), for the
            same purpose. Defaults to board.moveLog.

    Returns:
        (start, end), or None if there is no legal move. With the C++ engine it
        is an AIMove, whose .promotion says which piece a promoting pawn becomes.
    """
    if level is not None:
        level = max(MIN_LEVEL, min(MAX_LEVEL, level))
        depth = LEVELS[level]['python']
    g = native_game(board, moves)
    if g is not None:
        if level is not None:
            limits = native_limits(level)
        else:
            limits = dict(NATIVE_LEVELS.get(depth) or dict(max_depth=max(1, depth * 2), tie_margin=0))
        if not randomize:
            limits['tie_margin'] = 0
        found = g.search(seed=random.getrandbits(32) if randomize else 0, **limits)
        if not found.found:
            return None
        return AIMove(engine_native.square_name(found.start), engine_native.square_name(found.end),
                      found.promotion_letter)
    return python_best_move(board, depth, randomize, history)


def python_best_move(board: Board, depth: int = 3, randomize: bool = True,
                     history: list[str] | None = None) -> tuple[str, str] | None:
    """best_move with the pure-Python search (depth = half-moves searched)."""
    maximizing = board.state["whiteTurn"]
    seen = set(board.positions if history is None else history)
    score, move = minimax(board, depth, float('-inf'), float('inf'), maximizing,
                          shuffle=randomize, seen=seen)
    return move


def analyse(board: Board, depth: int, engine=None) -> tuple[float, tuple[str, str] | None]:
    """(score, best move) for the position, searched `depth` half-moves deep.
    The score is in centipawns from White's side; the move is None when the
    game is over. engine: a C++ game already set to this position (see
    native_game), to save setting one up."""
    g = engine if engine is not None else native_game(board)
    if g is not None:
        found = g.search(max_depth=max(1, depth))
        best = AIMove(engine_native.square_name(found.start), engine_native.square_name(found.end),
                      found.promotion_letter) if found.found else None
        return found.score, best
    return minimax(board.copy(), depth, float('-inf'), float('inf'), board.state["whiteTurn"])


def accepts_draw(board: Board, ai_is_white: bool) -> bool:
    """Whether the AI accepts a draw offer: yes if it's clearly worse, or if it
    is about level and the game has gone on a while (20+ moves each)."""
    score = quiesce(board.copy(), float('-inf'), float('inf'))
    mine = score if ai_is_white else -score
    return mine <= -50 or (mine <= 50 and len(board.moveLog) >= 40)
