"""The chess game: a record kept in Python on top of the C++ engine.

The engine (engine/ + native/, written in C++) decides the rules: which moves
are legal, check and mate, and what a move does to the board. On the desktop
it is a compiled library loaded by engine_native.py; in the browser the same
code runs as WebAssembly (engine_web.py).

Board, below, keeps everything around that: the squares (for drawing), whose
turn it is, undo/redo, move notation, PGN, and the list of earlier positions
for the repetition rule.
"""
import sys
import threading

if sys.platform == 'emscripten':
    import engine_web as engine      # the engine in the web page
else:
    import engine_native as engine   # the engine as a compiled library

# Colour constants
EMPTY = 0
WHITE = 1
BLACK = 2
OUT_OF_BOUNDS = 3

_thread = threading.local()  # each thread gets its own engine game to ask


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
        """This thread's engine game, set to this position. None if the engine
        can't load the position (for example one without both kings): there
        are then no legal moves and nobody is in check. Raises RuntimeError
        when there is no engine at all."""
        # The engine ends the game itself on the 50-move rule; here Board does
        # that (isDraw), so the engine is always asked with a fresh clock.
        fen = self.toFEN(whiteToMove).rsplit(' ', 2)[0] + ' 0 1'
        game = getattr(_thread, 'game', None)
        if game is None:
            game = _thread.game = engine.Game()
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
            them = not (self.colour(start) == WHITE)
            if temp.move(start, end, False, promotion) and temp.inCheck(them):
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
        """True if start->end is a legal move for the side to move."""
        if not (self.onBoard(start) and self.onBoard(end)):
            return False
        if self.colour(start) != (WHITE if self.state["whiteTurn"] else BLACK):
            return False
        game = self._engine()
        if game is None:
            return False
        quiet, captures = game.legal_from(_square(start))
        return _square(end) in quiet or _square(end) in captures

    def move(self, start: str, end: str, test: bool = True, promotion: str = 'Q') -> bool:
        """Play a move. promotion is the piece a pawn becomes on the last rank
        ('Q', 'R', 'B' or 'N'; queen by default). Returns False, changing
        nothing, if the move isn't legal.
        test=False skips the check up front, for callers that already know
        the move is legal (replaying a game, moves from legalMoves()); the
        engine still refuses anything illegal."""
        if not (self.onBoard(start) and self.onBoard(end)):
            return False
        if self.recording or test:
            # A recorded move is written down before it is played, so it has
            # to be known to be legal first
            if not self.isLegal(start, end):
                return False
        promotion = promotion.upper() if promotion.upper() in ('Q', 'R', 'B', 'N') else 'Q'

        # Save the position for undo, and log the move (real games only -
        # throwaway copies never undo)
        if self.recording:
            self.history.append(''.join(cell for row in self.board for cell in row))
            self.pastStates.append(self.state.copy())
            self.moveLog.append((start, end, self.notation(start, end, promotion), promotion))
            self.redoStack.clear()  # a new move makes the undone moves unreachable

        if not self._apply(start, end, promotion):
            return False  # only reachable with test=False on a copy

        # Threefold repetition: the same position (incl. turn and castling) a 3rd time
        if self.recording:
            key = self.positionKey()
            self.positions.append(key)
            if self.positions.count(key) >= 3:
                self.gameDraw = True

        return True

    def _apply(self, start: str, end: str, promotion: str) -> bool:
        """Have the engine make the move and copy the new position here.
        False (nothing changed) if the engine refuses the move."""
        game = self._engine()
        if game is None:
            return False
        piece = self.name(start)
        capture = self.colour(end) != EMPTY or (piece in ('P', 'p') and start[0] != end[0])
        if not game.move(_square(start), _square(end), promotion):
            return False
        cells = game.board()
        castling = game.fen().split(' ')[2]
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
        game = self._engine(isWhite)
        return game is not None and game.in_check(isWhite)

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
        game = self._engine(whiteToMove)
        return game is not None and game.has_legal_move()

    def legalFiltered(self, target: str) -> tuple[list[str], list[str]]:
        """The legal moves of the piece on `target`, as (moves to empty
        squares, captures). The piece may belong to either side: for the side
        not on move, it is what the piece could do if it were its turn."""
        if not self.onBoard(target) or self.colour(target) not in (WHITE, BLACK):
            return [], []
        game = self._engine(self.colour(target) == WHITE)
        if game is None:
            return [], []
        quiet, captures = game.legal_from(_square(target))
        return [_squareName(i) for i in quiet], [_squareName(i) for i in captures]
