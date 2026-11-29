"""Simple chess AI using minimax with alpha-beta pruning."""

import random
from game import Board, WHITE, BLACK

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

# Bonus for pieces being in the center
CENTER_SQUARES = {'d4', 'e4', 'd5', 'e5'}
EXTENDED_CENTER = {'c3', 'd3', 'e3', 'f3', 'c4', 'f4', 'c5', 'f5', 'c6', 'd6', 'e6', 'f6'}


def evaluate(board: Board) -> float:
    """Evaluate the board position. Positive = white advantage, negative = black."""
    if board.isMate(True): return -99999
    if board.isMate(False): return 99999
    if board.isDraw(True) or board.isDraw(False): return 0

    score = 0

    for r in range(8):
        for c in range(8):
            piece = board.board[r][c]
            score += PIECE_VALUES.get(piece, 0)

            sq = board.chessPos(r, c)
            if piece != '0' and piece != 'X':
                # Small bonus for center control
                if sq in CENTER_SQUARES:
                    score += 10 if piece.isupper() else -10
                elif sq in EXTENDED_CENTER:
                    score += 5 if piece.isupper() else -5

    return score


def _fast_evaluate(board: Board) -> float:
    """Quick material + center score (no mate checks)."""
    score = 0
    others = 0  # pieces other than kings, to spot dead draws cheaply
    for r in range(8):
        row = board.board[r]
        for c in range(8):
            piece = row[c]
            if piece == '0' or piece == 'X':
                continue
            if piece not in ('K', 'k'):
                others += 1
            score += PIECE_VALUES[piece]
            # Center bonus by index: rows/cols 3-4 = d4/e4/d5/e5, 2-5 = extended ring
            if 3 <= r <= 4 and 3 <= c <= 4:
                score += 10 if piece.isupper() else -10
            elif 2 <= r <= 5 and 2 <= c <= 5:
                score += 5 if piece.isupper() else -5
    # Neither side can mate (e.g. K+N v K): it's a draw whatever the material says
    if others <= 2 and board.insufficientMaterial():
        return 0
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


def minimax(board: Board, depth: int, alpha: float, beta: float, maximizing: bool,
            shuffle: bool = False) -> tuple[float, tuple[str, str] | None]:
    """Minimax with alpha-beta pruning.

    Returns (score, best_move) where best_move is (start, end) or None.
    shuffle=True randomises the order of equally good moves (used at the root
    so the AI doesn't play the same game every time).
    """
    whiteToMove = board.state["whiteTurn"]

    if depth == 0:
        return quiesce(board, alpha, beta), None

    # Mate score grows with remaining depth so mates closer to the root
    # (faster mates) outscore slower ones and the AI converts instead of shuffling
    mate = 99999 + depth

    moves = get_all_moves(board, whiteToMove)
    if not moves:
        if board.inCheck(whiteToMove):
            return (-mate if whiteToMove else mate), None
        return 0, None  # stalemate

    if shuffle:
        random.shuffle(moves)  # ties go to whichever comes first
    # Order moves for better alpha-beta pruning (stable sort keeps the shuffle among equals)
    if depth >= 2:
        _order_moves(board, moves)

    best_move = None
    found_legal = False

    if maximizing:
        max_eval = float('-inf')
        for start, end in moves:
            temp = board.copy()
            if not temp.move(start, end, False):
                continue
            if temp.inCheck(whiteToMove):
                continue
            found_legal = True
            score, _ = minimax(temp, depth - 1, alpha, beta, False)
            if score > max_eval:
                max_eval = score
                best_move = (start, end)
            alpha = max(alpha, score)
            if beta <= alpha:
                break
        if not found_legal:
            if board.inCheck(whiteToMove):
                return -mate, None
            return 0, None
        return max_eval, best_move
    else:
        min_eval = float('inf')
        for start, end in moves:
            temp = board.copy()
            if not temp.move(start, end, False):
                continue
            if temp.inCheck(whiteToMove):
                continue
            found_legal = True
            score, _ = minimax(temp, depth - 1, alpha, beta, True)
            if score < min_eval:
                min_eval = score
                best_move = (start, end)
            beta = min(beta, score)
            if beta <= alpha:
                break
        if not found_legal:
            if board.inCheck(whiteToMove):
                return mate, None
            return 0, None
        return min_eval, best_move


def best_move(board: Board, depth: int = 3, randomize: bool = True) -> tuple[str, str] | None:
    """Find the best move for the current side using minimax.

    Args:
        board: Current board state.
        depth: Search depth (higher = stronger but slower). Default 3.
        randomize: pick randomly among equally good moves, for variety.

    Returns:
        (start, end) tuple, or None if no legal moves.
    """
    maximizing = board.state["whiteTurn"]
    score, move = minimax(board, depth, float('-inf'), float('inf'), maximizing, shuffle=randomize)
    return move
