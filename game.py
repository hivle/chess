"""Chess rules and game record.

Board has two rules backends behind one interface:
  - 'native': the C++ engine in engine/ (loaded by engine_native.py) decides
    which moves are legal, whether a king is in check, and makes the moves.
    In the browser it is the same engine compiled to WebAssembly
    (engine_web.py).
  - 'python': the original pure-Python rules below. Used when the engine
    isn't there, or when CHESS_BACKEND=python.
Python always keeps the game record (undo/redo, move notation, PGN, the
repetition list), and answers for positions the engine can't load (for
example a test position with no kings).
"""
import os
import threading

import sys

if sys.platform == 'emscripten':
    # In the browser the same engine is WebAssembly in the page; engine_web.Game
    # has the methods of engine_native.Game
    import engine_web as engine_native
else:
    try:
        import engine_native
    except ImportError:  # e.g. a build without ctypes
        engine_native = None

# Colour constants
EMPTY = 0
WHITE = 1
BLACK = 2
OUT_OF_BOUNDS = 3

# Direction constants: (file_delta, rank_delta)
# Positive rank = toward rank 8 (white's forward), positive file = toward h-file
UP = (0, 1)
DOWN = (0, -1)
LEFT = (-1, 0)
RIGHT = (1, 0)
UP_LEFT = (-1, 1)
UP_RIGHT = (1, 1)
DOWN_LEFT = (-1, -1)
DOWN_RIGHT = (1, -1)

ROOK_DIRS = [UP, DOWN, LEFT, RIGHT]
BISHOP_DIRS = [UP_LEFT, UP_RIGHT, DOWN_LEFT, DOWN_RIGHT]
ALL_DIRS = ROOK_DIRS + BISHOP_DIRS

KNIGHT_JUMPS = [
    (-2, -1), (-2, 1), (-1, -2), (-1, 2),
    (1, -2), (1, 2), (2, -1), (2, 1)
]


_backend = 'python'
_thread = threading.local()  # each thread gets its own engine game to ask


def set_backend(name: str) -> str:
    """Choose the rules backend: 'native', 'python' or 'auto' (native if the
    library loads). Returns the backend now in use. Asking for 'native'
    without the library raises RuntimeError."""
    global _backend
    have = engine_native is not None and engine_native.available()
    if name == 'native' and not have:
        why = engine_native.load_error() if engine_native else "engine_native can't be imported"
        raise RuntimeError(f"native chess engine not available: {why}")
    _backend = 'native' if (name == 'native' or (name == 'auto' and have)) else 'python'
    return _backend


def backend() -> str:
    """'native' (C++ engine) or 'python'."""
    return _backend


# CHESS_BACKEND=python forces the Python rules; =native insists on the engine
set_backend(os.environ.get('CHESS_BACKEND', 'auto').lower() or 'auto')


def _square(name: str) -> int:
    """'e4' -> the engine's square number (row * 8 + col, a8 = 0)."""
    return (ord('8') - ord(name[1])) * 8 + (ord(name[0]) - ord('a'))


def _squareName(index: int) -> str:
    return chr(ord('a') + index % 8) + chr(ord('8') - index // 8)


# Lowercase for Black pieces, uppercase for White, 'N' is for knight
class Board:
    def __init__(self):
        self._whitePieces = ['R','N','B','Q','K','P']
        self._blackPieces = ['r','n','b','q','k','p']

        self.state: dict[str, bool | int] = {
            "whiteTurn": True,
            "whiteCastle": True,
            "blackCastle": True,
            "whiteCastleLong": True,
            "blackCastleLong": True,
            "repeatedMoves": 0
        }

        self.gameDraw = False

        self.board = [
            ['r','n','b','q','k','b','n','r'],
            ['p','p','p','p','p','p','p','p'],
            ['0','0','0','0','0','0','0','0'],
            ['0','0','0','0','0','0','0','0'],
            ['0','0','0','0','0','0','0','0'],
            ['0','0','0','0','0','0','0','0'],
            ['P','P','P','P','P','P','P','P'],
            ['R','N','B','Q','K','B','N','R']]

        self.loadedResult = None  # the Result header of a game loaded from PGN
        self.recording = True  # False on look-ahead copies: skip undo/log bookkeeping
        self.history = []      # board snapshots, for undo
        self.pastStates = []   # state dicts, for undo
        self.moveLog = []      # (start, end, notation, promotion) of every move played
        self.redoStack = []    # (start, end, promotion) of undone moves, for redo
        # Position keys for threefold repetition (board + turn + castling rights)
        self.positions = [self.positionKey()]

    def positionKey(self) -> str:
        """Identify a position for repetition: two positions are the same only
        if the pieces, side to move, castling rights and en passant rights all
        match. The en passant ghost 'X' only counts when a pawn could actually
        take it - otherwise it doesn't change what either side can do."""
        s = self.state
        cells = ''.join(cell for row in self.board for cell in row)
        if 'X' in cells:
            # White captures onto rank 6 (row 2) from rank 5; Black onto rank 3 (row 5)
            row, pawnRow, pawn = (2, 3, 'P') if s["whiteTurn"] else (5, 4, 'p')
            live = False
            for c in range(8):
                if self.board[row][c] == 'X':
                    live = any(0 <= c + d < 8 and self.board[pawnRow][c + d] == pawn for d in (-1, 1))
            cells = cells.replace('X', 'X' if live else '0')
        flags = ''.join('1' if s[k] else '0' for k in
                        ("whiteTurn", "whiteCastle", "whiteCastleLong", "blackCastle", "blackCastleLong"))
        return cells + flags

    def toFEN(self, whiteToMove: bool | None = None) -> str:
        """The position as FEN text. whiteToMove overrides whose turn it is.
        The move number is always 1 (the board doesn't count moves)."""
        s = self.state
        white = s["whiteTurn"] if whiteToMove is None else whiteToMove
        rows = []
        for row in self.board:
            text, empties = '', 0
            for cell in row:
                if cell in ('0', 'X'):
                    empties += 1
                else:
                    text += (str(empties) if empties else '') + cell
                    empties = 0
            rows.append(text + (str(empties) if empties else ''))
        castling = ''.join(letter for letter, key in (('K', "whiteCastle"), ('Q', "whiteCastleLong"),
                                                      ('k', "blackCastle"), ('q', "blackCastleLong")) if s[key])
        # The en passant ghost: on rank 6 for White to take, rank 3 for Black
        epRow = 2 if white else 5
        ep = '-'
        if 'X' in self.board[epRow]:
            ep = self.chessPos(epRow, self.board[epRow].index('X'))
        clock = max(0, int(s["repeatedMoves"]))
        return f"{'/'.join(rows)} {'w' if white else 'b'} {castling or '-'} {ep} {clock} 1"

    def _engine(self, whiteToMove: bool | None = None):
        """This thread's C++ engine game, set to this position - or None when
        the Python rules should answer (backend is 'python', or the engine
        can't load the position)."""
        if _backend != 'native':
            return None
        # The engine ends the game itself on the 50-move rule; here Python does
        # that (isDraw), so the engine is always asked with a fresh clock.
        fen = self.toFEN(whiteToMove).rsplit(' ', 2)[0] + ' 0 1'
        game = getattr(_thread, 'game', None)
        if game is None:
            game = _thread.game = engine_native.Game()
            _thread.fen = None
        if _thread.fen != fen:
            _thread.fen = fen if game.set_fen(fen) else None
        return game if _thread.fen == fen else None

    def isPromotion(self, start: str, end: str) -> bool:
        """True if moving start->end takes a pawn to the last rank."""
        piece = self.name(start)
        return (piece == 'P' and end[1] == '8') or (piece == 'p' and end[1] == '1')

    def notation(self, start: str, end: str, promotion: str = 'Q', suffix: bool = True) -> str:
        """Standard algebraic notation (SAN) for a move about to be played, as in
        PGN files: 'e4', 'Nf3', 'exd5', 'Nbd7', 'O-O', 'e8=N', 'Qh5+', 'Qf7#'.
        suffix=False leaves off the '+'/'#' check marks (cheaper)."""
        piece = self.name(start)
        isPawn = piece in ('P', 'p')
        if piece in ('K', 'k') and abs(ord(end[0]) - ord(start[0])) == 2:
            text = 'O-O' if end[0] == 'g' else 'O-O-O'
        elif isPawn:
            capture = self.colour(end) != EMPTY or self.name(end) == 'X'
            text = (start[0] + 'x' if capture else '') + end
            if end[1] in ('1', '8'):
                text += '=' + promotion.upper()
        else:
            text = piece.upper()
            # Another identical piece that could also go there? Then say which one.
            rivals = [self.chessPos(r, c) for r in range(8) for c in range(8)
                      if self.board[r][c] == piece and self.chessPos(r, c) != start]
            rivals = [sq for sq in rivals if self.isLegal(sq, end)]
            if rivals:
                if all(sq[0] != start[0] for sq in rivals):
                    text += start[0]
                elif all(sq[1] != start[1] for sq in rivals):
                    text += start[1]
                else:
                    text += start
            text += ('x' if self.colour(end) != EMPTY else '') + end
        if suffix:
            temp = self.copy()
            temp.move(start, end, False, promotion)
            them = not (self.colour(start) == WHITE)
            if temp.inCheck(them):
                text += '+' if temp._hasLegalMove(them) else '#'
        return text

    def legalMoves(self) -> list[tuple[str, str]]:
        """Every legal (start, end) move for the side to move."""
        clr = WHITE if self.state["whiteTurn"] else BLACK
        moves = []
        for r in range(8):
            for c in range(8):
                sq = self.chessPos(r, c)
                if self.colour(sq) == clr:
                    empty, attacks = self.legalFiltered(sq)
                    moves += [(sq, t) for t in attacks + empty]
        return moves

    def result(self) -> str:
        """PGN result: '1-0', '0-1', '1/2-1/2', or '*' if the game is still going."""
        toMove = self.state["whiteTurn"]
        if self.isMate(toMove):
            return '0-1' if toMove else '1-0'
        if self.isDraw(toMove):
            return '1/2-1/2'
        return '*'

    def toPGN(self, result: str | None = None, white: str = "White", black: str = "Black",
              extra: dict | None = None) -> str:
        """The game as a PGN file, which other chess programs can open.
        result overrides the automatic result (e.g. after a resignation).
        extra: more headers to add, e.g. {"TimeControl": "300"}."""
        import datetime
        result = result or self.result()
        now = datetime.datetime.now()
        headers = [("Event", "Casual game"), ("Site", "Local"),
                   ("Date", now.strftime("%Y.%m.%d")), ("Round", "-"),
                   ("White", white), ("Black", black), ("Result", result),
                   ("Time", now.strftime("%H:%M:%S"))]
        headers += list((extra or {}).items())
        head = ''.join(f'[{k} "{v}"]\n' for k, v in headers)
        return f"{head}\n{(self.moveText() + ' ' + result).strip()}\n"

    @classmethod
    def fromPGN(cls, text: str) -> 'Board':
        """Load a game from PGN text, replaying every move through the normal
        rules. Raises ValueError on a move that isn't legal. Only games from the
        normal starting position are supported."""
        import re
        if re.search(r'\[\s*FEN\s', text):
            raise ValueError("games from a custom start position (FEN) aren't supported")
        body = re.sub(r'\[[^\]]*\]', ' ', text)          # headers
        body = re.sub(r'\{[^}]*\}|;[^\n]*', ' ', body)     # comments
        while re.search(r'\([^()]*\)', body):            # side variations, innermost first
            body = re.sub(r'\([^()]*\)', ' ', body)
        body = re.sub(r'\$\d+|\d+\.(\.\.)?', ' ', body)   # annotations, move numbers
        board = cls()
        m = re.search(r'\[\s*Result\s+"([^"]*)"\s*\]', text)
        board.loadedResult = m.group(1) if m else None
        for token in body.split():
            if token in ('1-0', '0-1', '1/2-1/2', '*'):
                break
            want = token.rstrip('+#!?').replace('0-0-0', 'O-O-O').replace('0-0', 'O-O')
            promo = 'Q'
            m = re.search(r'=?([QRBN])$', want)
            if m and re.match(r'^[a-h](x[a-h])?[18]', want):
                promo, want = m.group(1), want[:m.start()] + '=' + m.group(1)
            for start, end in board.legalMoves():
                if board.notation(start, end, promo, suffix=False) == want:
                    board.move(start, end, False, promo)
                    break
            else:
                raise ValueError(f"illegal or unreadable move {token!r} after: {board.moveText() or 'start'}")
        return board

    def moveText(self) -> str:
        """The game so far, e.g. '1. e2-e4 e7-e5 2. Ng1-f3'."""
        parts = []
        for i, (_, _, text, _) in enumerate(self.moveLog):
            if i % 2 == 0:
                parts.append(f"{i // 2 + 1}.")
            parts.append(text)
        return ' '.join(parts)

    def __str__(self) -> str:
        return self.boardText(whiteView=True)

    def boardText(self, whiteView: bool = True) -> str:
        """Text picture of the board, from White's side or (whiteView=False) Black's."""
        ranks = range(8, 0, -1) if whiteView else range(1, 9)
        files = 'abcdefgh' if whiteView else 'hgfedcba'
        result = ""
        for rank in ranks:
            row = self.board[8 - rank] if whiteView else self.board[8 - rank][::-1]
            result += f"   ---------------------------------\n {rank} | "
            for piece in row:
                result += f"{' ' if piece in ('0', 'X') else piece} | "
            result += "\n"
        result += "   ---------------------------------\n    " + "   ".join(files) + "\n"
        return result

    def isEnemy(self, squareOne: str, squareTwo: str) -> bool:
        pieceOne = self.name(squareOne)
        pieceTwo = self.name(squareTwo)
        # En passant marker counts as enemy only for pawns
        if pieceOne == 'X' or pieceTwo == 'X':
            return pieceOne in ('P', 'p') or pieceTwo in ('P', 'p')
        elif pieceOne in self._whitePieces:
            return pieceTwo in self._blackPieces
        elif pieceTwo in self._whitePieces:
            return pieceOne in self._blackPieces
        return False

    def listPos(self, square: str) -> tuple[int, int]:
        """Translate chess coordinates (e.g. 'e4') to board indexes (row, col)."""
        row = ord('8') - ord(square[1])
        col = ord(square[0]) - ord('a')
        return row, col

    def chessPos(self, row: int, col: int) -> str:
        """Translate board indexes (row, col) to chess coordinates (e.g. 'e4')."""
        return chr(ord('a') + col) + chr(ord('8') - row)

    def colour(self, target: str) -> int:
        """Return EMPTY, WHITE, BLACK, or OUT_OF_BOUNDS for a square."""
        val = self.name(target)
        if val in self._whitePieces:
            return WHITE
        elif val in self._blackPieces:
            return BLACK
        elif val in ('0', 'X'):
            return EMPTY
        return OUT_OF_BOUNDS

    def setValue(self, target: str, new: str):
        x, y = self.listPos(target)
        self.board[x][y] = new

    def copy(self) -> 'Board':
        """Cheap copy for trying out moves. Skips undo history, which
        look-ahead never needs and which grows every move."""
        b = object.__new__(Board)
        b._whitePieces = self._whitePieces
        b._blackPieces = self._blackPieces
        b.state = self.state.copy()
        b.gameDraw = self.gameDraw
        b.board = [row[:] for row in self.board]
        b.recording = False
        b.history = []
        b.pastStates = []
        b.moveLog = []
        b.redoStack = []
        b.positions = []
        return b

    @staticmethod
    def onBoard(square: str) -> bool:
        return len(square) == 2 and 'a' <= square[0] <= 'h' and '1' <= square[1] <= '8'

    def isLegal(self, start: str, end: str) -> bool:
        """True if start->end is a fully legal move for the side to move."""
        if not (self.onBoard(start) and self.onBoard(end)):
            return False
        if self.colour(start) != (WHITE if self.state["whiteTurn"] else BLACK):
            return False
        engine = self._engine()
        if engine is not None:
            quiet, captures = engine.legal_from(_square(start))
            return _square(end) in quiet or _square(end) in captures
        empty, attacks = self.legal(start)
        if end not in empty and end not in attacks:
            return False
        temp = self.copy()
        temp.move(start, end, False)
        return not temp.inCheck(self.state["whiteTurn"])

    def move(self, start: str, end: str, test: bool = True, promotion: str = 'Q') -> bool:
        """Execute a move. promotion is the piece a pawn becomes on the last rank
        ('Q', 'R', 'B' or 'N'; queen by default).
        If test=True, reject anything that isn't a legal move
        (wrong side, impossible for the piece, or leaves own king in check).
        test=False skips validation - for the AI and internal look-ahead,
        which only feed it moves from legal()."""
        if test and not self.isLegal(start, end):
            return False
        promotion = promotion.upper() if promotion.upper() in ('Q', 'R', 'B', 'N') else 'Q'
        isWhite = self.colour(start) == WHITE

        # Save board state for undo, and log the move (real games only - the
        # AI's throwaway copies never undo, and this would slow the search)
        if self.recording:
            self.history.append(''.join(cell for row in self.board for cell in row))
            self.pastStates.append(self.state.copy())
            self.moveLog.append((start, end, self.notation(start, end, promotion), promotion))
            self.redoStack.clear()  # a new move makes the undone moves unreachable

        # Real moves are made by the engine; look-ahead copies trying unchecked
        # moves (the Python AI) and positions the engine can't load use Python.
        if not ((self.recording or test) and self._applyNative(start, end, promotion)):
            self._applyPython(start, end, promotion, isWhite)

        # Threefold repetition: the same position (incl. turn and castling) a 3rd time
        if self.recording:
            key = self.positionKey()
            self.positions.append(key)
            if self.positions.count(key) >= 3:
                self.gameDraw = True

        return True

    def _applyNative(self, start: str, end: str, promotion: str) -> bool:
        """Make the move with the C++ engine and copy the result here.
        False (nothing changed) if the engine isn't in use or refuses the move."""
        engine = self._engine()
        if engine is None:
            return False
        piece = self.name(start)
        capture = self.isEnemy(start, end)
        if not engine.move(_square(start), _square(end), promotion):
            return False
        cells = engine.board()
        castling = engine.fen().split(' ')[2]
        _thread.fen = None  # the engine game moved on; set it up afresh next time

        for r in range(8):
            for c in range(8):
                cell = cells[r * 8 + c]
                self.board[r][c] = '0' if cell == ' ' else cell
        # Ghost square behind a pawn that just moved two squares (for en passant)
        if piece in ('P', 'p') and abs(int(end[1]) - int(start[1])) == 2:
            self.setValue(start[0] + str((int(start[1]) + int(end[1])) // 2), 'X')
        s = self.state
        s["whiteTurn"] = not s["whiteTurn"]
        s["whiteCastle"], s["whiteCastleLong"] = 'K' in castling, 'Q' in castling
        s["blackCastle"], s["blackCastleLong"] = 'k' in castling, 'q' in castling
        s["repeatedMoves"] = 0 if (capture or piece in ('P', 'p')) else s["repeatedMoves"] + 1
        return True

    def _applyPython(self, start: str, end: str, promotion: str, isWhite: bool):
        """Make the move with the Python rules (no legality check)."""
        self.state["repeatedMoves"] += 1
        if self.isEnemy(start, end):
            self.state["repeatedMoves"] = 0

        piece = self.name(start)

        # En passant capture: remove the pawn that was passed
        if piece in ('P', 'p') and self.name(end) == 'X':
            self.setValue(self.look(end, DOWN if isWhite else UP), '0')

        # Clear old en passant markers
        for i in range(8):
            if self.board[2][i] == 'X': self.board[2][i] = '0'
            if self.board[5][i] == 'X': self.board[5][i] = '0'

        if piece in ('P', 'p'):
            self.state["repeatedMoves"] = 0
            # Double push: mark the skipped square for en passant
            fwd = UP if isWhite else DOWN
            one = self.look(start, fwd)
            two = self.look(one, fwd)
            if end == two:
                self.setValue(one, 'X')

        elif piece == 'K':
            if self.state["whiteCastle"] and end == 'g1':
                self.setValue('f1', 'R')
                self.setValue('h1', '0')
            elif self.state["whiteCastleLong"] and end == 'c1':
                self.setValue('d1', 'R')
                self.setValue('a1', '0')

        elif piece == 'k':
            if self.state["blackCastle"] and end == 'g8':
                self.setValue('f8', 'r')
                self.setValue('h8', '0')
            elif self.state["blackCastleLong"] and end == 'c8':
                self.setValue('d8', 'r')
                self.setValue('a8', '0')

        # Move piece
        self.setValue(end, piece)
        self.setValue(start, '0')
        self.state["whiteTurn"] = not self.state["whiteTurn"]

        # Promote a pawn that reached the last rank to the chosen piece
        for i in range(8):
            if self.board[0][i] == 'P': self.board[0][i] = promotion
            if self.board[7][i] == 'p': self.board[7][i] = promotion.lower()

        # Revoke castling rights when king or rook moves, or a rook is captured
        if start in ('h1', 'e1') or end == 'h1': self.state["whiteCastle"] = False
        if start in ('a1', 'e1') or end == 'a1': self.state["whiteCastleLong"] = False
        if start in ('h8', 'e8') or end == 'h8': self.state["blackCastle"] = False
        if start in ('a8', 'e8') or end == 'a8': self.state["blackCastleLong"] = False

    def back(self) -> bool:
        """Undo the last move. It can be replayed with forward()."""
        if not self.history:
            return False
        last = self.history.pop()
        lastState = self.pastStates.pop()
        for i in range(8):
            for j in range(8):
                self.board[i][j] = last[i * 8 + j]
        self.state.update(lastState)
        if self.moveLog:
            start, end, _, promotion = self.moveLog.pop()
            self.redoStack.append((start, end, promotion))
        if len(self.positions) > 1:
            self.positions.pop()
        # Undoing past a repetition clears the draw
        self.gameDraw = any(self.positions.count(p) >= 3 for p in set(self.positions))
        return True

    def forward(self) -> bool:
        """Redo the last undone move."""
        if not self.redoStack:
            return False
        start, end, promotion = self.redoStack.pop()
        remaining = self.redoStack[:]
        self.move(start, end, False, promotion)  # it was legal when first played
        self.redoStack = remaining    # move() clears redo; keep the rest
        return True

    def look(self, target: str, direction: tuple[int, int]) -> str:
        """Return the square in 'direction' from target, or '00' if off-board."""
        letter = chr(ord(target[0]) + direction[0])
        number = chr(ord(target[1]) + direction[1])
        if 'a' <= letter <= 'h' and '1' <= number <= '8':
            return letter + number
        return '00'

    def name(self, target: str) -> str:
        """Return the piece at target, or 'W' if out of bounds."""
        if 'a' <= target[0] <= 'h' and '1' <= target[1] <= '8':
            a, b = self.listPos(target)
            return self.board[a][b]
        return 'W'

    def locateKing(self, isWhite: bool) -> str:
        king = 'K' if isWhite else 'k'
        for r, row in enumerate(self.board):
            if king in row:
                return self.chessPos(r, row.index(king))

    def inCheck(self, isWhite: bool) -> bool:
        engine = self._engine(isWhite)
        if engine is not None:
            return engine.in_check(isWhite)
        return self.isAttacked(isWhite, self.locateKing(isWhite))

    def isMate(self, whiteToMove: bool) -> bool:
        if not self.inCheck(whiteToMove):
            return False
        return not self._hasLegalMove(whiteToMove)

    def insufficientMaterial(self) -> bool:
        """True when neither side can possibly checkmate: K v K, K+N v K,
        K+B v K, or only bishops that all stand on the same square colour."""
        others = []  # (piece, square colour) for everything except kings
        for r in range(8):
            for c in range(8):
                p = self.board[r][c]
                if p not in ('0', 'X', 'K', 'k'):
                    others.append((p.upper(), (r + c) % 2))
        if len(others) <= 1:
            return all(p in ('N', 'B') for p, _ in others)
        return all(p == 'B' for p, _ in others) and len({sq for _, sq in others}) == 1

    def isDraw(self, whiteToMove: bool) -> bool:
        # Fifty-move rule: 50 full moves = 100 half-moves without capture or pawn move
        if self.state["repeatedMoves"] >= 100: return True
        if self.gameDraw: return True
        if self.insufficientMaterial(): return True
        if self.inCheck(whiteToMove):
            return False
        return not self._hasLegalMove(whiteToMove)

    def _hasLegalMove(self, whiteToMove: bool) -> bool:
        engine = self._engine(whiteToMove)
        if engine is not None:
            return engine.has_legal_move()
        clr = WHITE if whiteToMove else BLACK
        for r in range(8):
            for c in range(8):
                sq = self.chessPos(r, c)
                if self.colour(sq) == clr:
                    moves, attacks = self.legal(sq)
                    for target in moves + attacks:
                        temp = self.copy()
                        temp.move(sq, target, False)
                        if not temp.inCheck(whiteToMove):
                            return True
        return False

    def _slidingMoves(self, target: str, directions: list) -> tuple[list[str], list[str]]:
        """Shared logic for rook, bishop, and queen."""
        emptySquares = []
        attacks = []
        for d in directions:
            current = self.look(target, d)
            while self.colour(current) == EMPTY:
                emptySquares.append(current)
                current = self.look(current, d)
            if self.isEnemy(current, target):
                attacks.append(current)
        return emptySquares, attacks

    def _knightHelper(self, target: str) -> tuple[list[str], list[str]]:
        emptySquares = []
        attacks = []
        for jump in KNIGHT_JUMPS:
            sq = self.look(target, jump)
            if sq != '00':
                if self.colour(sq) == EMPTY:
                    emptySquares.append(sq)
                elif self.isEnemy(sq, target):
                    attacks.append(sq)
        return emptySquares, attacks

    def _kingHelper(self, target: str) -> tuple[list[str], list[str]]:
        isWhite = self.colour(target) == WHITE
        emptySquares = []
        attacks = []

        for d in ALL_DIRS:
            sq = self.look(target, d)
            if sq != '00':
                if self.colour(sq) == EMPTY:
                    emptySquares.append(sq)
                elif self.isEnemy(sq, target):
                    attacks.append(sq)

        # Castling (only on this king's turn, from its home square, with the rook still home)
        if self.state["whiteTurn"] == isWhite and target == ('e1' if isWhite else 'e8'):
            danger = self.danger(isWhite)
            rook = 'R' if isWhite else 'r'
            if target not in danger:
                # Queenside
                d1 = self.look(target, LEFT)
                c1 = self.look(target, (-2, 0))
                b1 = self.look(target, (-3, 0))
                canLong = (isWhite and self.state["whiteCastleLong"]) or (not isWhite and self.state["blackCastleLong"])
                if canLong and self.name(self.look(target, (-4, 0))) == rook \
                        and self.colour(d1) == EMPTY and self.colour(c1) == EMPTY and self.colour(b1) == EMPTY:
                    if d1 not in danger and c1 not in danger:
                        emptySquares.append(c1)
                # Kingside
                f1 = self.look(target, RIGHT)
                g1 = self.look(target, (2, 0))
                canShort = (isWhite and self.state["whiteCastle"]) or (not isWhite and self.state["blackCastle"])
                if canShort and self.name(self.look(target, (3, 0))) == rook \
                        and self.colour(f1) == EMPTY and self.colour(g1) == EMPTY:
                    if f1 not in danger and g1 not in danger:
                        emptySquares.append(g1)

        return emptySquares, attacks

    def _pawnHelper(self, target: str) -> tuple[list[str], list[str]]:
        emptySquares = []
        attacks = []
        isWhite = self.colour(target) == WHITE
        fwd = UP if isWhite else DOWN
        startRank = '2' if isWhite else '7'

        one = self.look(target, fwd)
        if self.name(one) == '0':
            emptySquares.append(one)
            two = self.look(one, fwd)
            if target[1] == startRank and self.name(two) == '0':
                emptySquares.append(two)

        # Diagonal captures (including en passant)
        for side_dir in (UP_LEFT, UP_RIGHT) if isWhite else (DOWN_LEFT, DOWN_RIGHT):
            diag = self.look(target, side_dir)
            if self.isEnemy(diag, target):
                attacks.append(diag)

        return emptySquares, attacks

    def legal(self, target: str) -> tuple[list[str], list[str]]:
        """Return pseudo-legal moves (may leave king in check)."""
        piece = self.name(target)
        match piece:
            case 'P' | 'p': return self._pawnHelper(target)
            case 'R' | 'r': return self._slidingMoves(target, ROOK_DIRS)
            case 'B' | 'b': return self._slidingMoves(target, BISHOP_DIRS)
            case 'Q' | 'q': return self._slidingMoves(target, ALL_DIRS)
            case 'N' | 'n': return self._knightHelper(target)
            case 'K' | 'k': return self._kingHelper(target)
            case _:         return [], []

    def legalFiltered(self, target: str) -> tuple[list[str], list[str]]:
        """Return only truly legal moves (excludes moves that leave king in check)."""
        isWhite = self.colour(target) == WHITE
        emptySquares, attacks = self.legal(target)
        # The engine answers for the side to move; for the other side's pieces
        # (only asked about in tests) the Python rules do.
        engine = self._engine() if (self.onBoard(target) and self.colour(target) ==
                                    (WHITE if self.state["whiteTurn"] else BLACK)) else None
        if engine is not None:
            quiet, captures = engine.legal_from(_square(target))
            # Same order as the Python rules give, so both backends agree exactly
            order = {sq: i for i, sq in enumerate(emptySquares + attacks)}
            rank = lambda sq: order.get(sq, len(order))
            return (sorted((_squareName(i) for i in quiet), key=rank),
                    sorted((_squareName(i) for i in captures), key=rank))
        def safe(sq):
            temp = self.copy()
            temp.move(target, sq, False)
            return not temp.inCheck(isWhite)
        return [sq for sq in emptySquares if safe(sq)], [sq for sq in attacks if safe(sq)]

    def isAttacked(self, side: bool, target: str) -> bool:
        """Return True if target square is attacked by the opponent of 'side'."""
        return target in self.danger(side)

    def danger(self, side: bool) -> list[str]:
        """Return list of squares attacked by the opponent of 'side'.

        Uses simplified attack patterns: pawns only attack diagonally,
        kings use basic moves (no castling), to avoid recursion.
        """
        bad = set()
        enemyColour = BLACK if side else WHITE
        for r in range(8):
            for c in range(8):
                sq = self.chessPos(r, c)
                if self.colour(sq) != enemyColour:
                    continue
                piece = self.name(sq)
                if piece in ('P', 'p'):
                    isWhite = piece == 'P'
                    for d in ((UP_LEFT, UP_RIGHT) if isWhite else (DOWN_LEFT, DOWN_RIGHT)):
                        diag = self.look(sq, d)
                        if diag != '00':
                            bad.add(diag)
                elif piece in ('K', 'k'):
                    for d in ALL_DIRS:
                        adj = self.look(sq, d)
                        if adj != '00':
                            bad.add(adj)
                else:
                    moves, attacks = self.legal(sq)
                    bad.update(moves)
                    bad.update(attacks)
        return list(bad)
