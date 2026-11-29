#!/usr/bin/env python3
"""Chess with a pygame window: menu, AI opponent, clock, save/load."""
import os
import sys
import threading
from game import Board
from ai import best_move, accepts_draw
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')  # no "Hello from pygame" line
from pygame import *

# Where the images/font are: next to this file normally, or - inside a
# PyInstaller .exe - in the temporary folder the exe unpacks itself into
HERE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
# Saved games: next to the program normally; next to the .exe / Linux app when
# built (the unpack folder is deleted on exit); in Documents for the Mac .app,
# since files inside an app bundle aren't meant to be written to
if not getattr(sys, 'frozen', False):
    SAVE_DIR = HERE
elif sys.platform == 'darwin':
    SAVE_DIR = os.path.join(os.path.expanduser('~'), 'Documents')
else:
    SAVE_DIR = os.path.dirname(sys.executable)
SAVE_FILE = os.path.join(SAVE_DIR, 'saved_game.pgn')
CLOCK_CHOICES = [None, 5 * 60, 10 * 60]  # seconds per side; None = no clock
AI_NAMES = {1: 'Easy', 2: 'Medium', 3: 'Hard'}


def load_images(path_to_directory):
    """Load piece images. Uses spritesheet.png if available, else individual files."""
    sheet_path = os.path.join(path_to_directory, 'spritesheet.png')
    if os.path.exists(sheet_path):
        return load_spritesheet(sheet_path)
    image_dict = {}
    for filename in os.listdir(path_to_directory):
        if filename.endswith('.png') and filename != 'spritesheet.png':
            path = os.path.join(path_to_directory, filename)
            key = filename[:-4]
            image_dict[key] = image.load(path)
    return image_dict


def load_spritesheet(path):
    """Load piece images from a sprite sheet.

    Layout: 6 columns (pawn, rook, knight, bishop, queen, king) x 2 rows (white, black)
    """
    sheet = image.load(path)
    sw, sh = sheet.get_size()
    tile_w, tile_h = sw // 6, sh // 2
    pieces_order = ['pawn', 'rook', 'knight', 'bishop', 'queen', 'king']
    images = {}
    for col, name in enumerate(pieces_order):
        white_rect = Rect(col * tile_w, 0, tile_w, tile_h)
        black_rect = Rect(col * tile_w, tile_h, tile_w, tile_h)
        images[name] = sheet.subsurface(white_rect).copy()
        images[name + '1'] = sheet.subsurface(black_rect).copy()
    return images


def formatTime(seconds: float) -> str:
    seconds = max(0, int(seconds + 0.999))  # round up: show 0:00 only when it's really out
    return f"{seconds // 60}:{seconds % 60:02d}"


class play:
    white, black = (230,196,146),(84,54,36)
    barColour, barText, barDim = (52, 34, 22), (240, 225, 200), (150, 125, 100)
    PROMO_CHOICES = ['Q', 'N', 'R', 'B']

    def __init__(self, side: bool = True, size: int = 600, flip: bool = False, ai_depth: int = 0):
        init()
        display.set_caption("Chess")
        iconPath = os.path.join(HERE, 'style', 'icon.png')
        if os.path.exists(iconPath):
            display.set_icon(image.load(iconPath))  # window / taskbar icon
        self.new = Board()
        self.flip = flip
        self.m = True            # True while the menu is showing
        self.side = side         # the colour you play (shown at the bottom)
        self.ai_depth = ai_depth  # 0 = no AI, 1-3 = AI difficulty
        self.running = True
        self.rawImages = load_images(os.path.join(HERE, 'style', 'pixle'))
        self.fontPath = os.path.join(HERE, 'Fonts', 'ka1.ttf')

        # Game state
        self.clockSetting = 0                     # index into CLOCK_CHOICES
        self.timeLeft = {True: None, False: None}  # seconds left for White/Black
        self.clockAt = {}  # moves played -> clocks at that moment, for undo/redo
        self.lastMoves = 0
        self.gameEnded = False
        self.gameOverText = None  # (headline, detail)
        self.forcedResult = None  # PGN result when the game ended without mate (resign, time...)
        self.checkedAt = None     # position last checked for game over
        self.toastText, self.toastUntil = None, 0
        self.confirmResignUntil = 0

        # Selection state
        self.isSelected = False
        self.selectedSquare = ''  # chess notation of selected piece
        self.tempresult = []
        self.tempattack = []
        self.promoPending = None  # (start, end) while the promotion picker is open
        self.mbhold = False       # mouse button held last frame
        self.click = False        # a new left click this frame, not yet used

        # Background AI: each search is tagged with a token; undo/redo/new game
        # bump the token so a search started on an old position is ignored
        self.aiToken = 0
        self.aiStartedToken = None
        self.aiResults = {}
        self.caption = None

        self.screen = display.set_mode((size, size + self._barHeight(size, size)), RESIZABLE)
        self.layout(*self.screen.get_size())

    # ── Layout ────────────────────────────────────────────────────────────

    @staticmethod
    def _barHeight(w, h):
        return max(28, min(w, h) // 16)

    def layout(self, w: int, h: int):
        """Fit the board and status bar to a window of w x h pixels."""
        self.width, self.height = w, h
        self.bar = self._barHeight(w, h)
        self.size = max(160, min(w, h - self.bar)) // 8 * 8
        self.square = self.size // 8
        self.pieceSize = self.square * 4 // 5
        self.cent = (self.square - self.pieceSize) // 2
        self.ox = max(0, (w - self.size) // 2)  # board's left edge (centred)
        self.oy = 0
        scaled = {k: transform.scale(v, (self.pieceSize, self.pieceSize)) for k, v in self.rawImages.items()}
        names = {'P': 'pawn', 'R': 'rook', 'B': 'bishop', 'Q': 'queen', 'N': 'knight', 'K': 'king'}
        self.pieceImages = {}
        for letter, name in names.items():
            self.pieceImages[letter] = scaled[name]
            self.pieceImages[letter.lower()] = scaled[name + '1']
        self.text = font.Font(self.fontPath, max(12, self.square // 2))
        self.small = font.Font(self.fontPath, max(10, self.bar * 9 // 20))
        self.medium = font.Font(self.fontPath, max(12, self.square * 3 // 10))
        self._makeHighlights()
        self.dim = Surface((self.size, self.size), SRCALPHA)
        self.dim.fill((0, 0, 0, 120))

    def _makeHighlights(self):
        """Chess.com-style square overlays, rebuilt whenever the board resizes."""
        sq = self.square
        centre = (sq // 2, sq // 2)
        # Yellow tint for the last move's two squares and the selected piece
        self.lastMoveTint = Surface((sq, sq), SRCALPHA)
        self.lastMoveTint.fill((255, 255, 51, 105))
        self.selectTint = self.lastMoveTint
        # Squares the selected piece can move to turn green; captures turn red
        self.moveTint = Surface((sq, sq), SRCALPHA)
        self.moveTint.fill((90, 190, 60, 130))
        self.captureTint = Surface((sq, sq), SRCALPHA)
        self.captureTint.fill((225, 60, 45, 140))
        # Check: red glow behind the king, strongest in the middle
        self.checkGlow = Surface((sq, sq), SRCALPHA)
        steps = max(8, sq // 3)
        for i in range(steps):  # outer rings first, each smaller ring a bit redder
            t = i / steps
            draw.circle(self.checkGlow, (255 - int(60 * (1 - t)), 0, 0, int(230 * t)),
                        centre, int(sq * 0.62 * (1 - t)) + 1)

    def resize(self, w: int, h: int):
        w, h = max(w, 320), max(h, 360)
        self.screen = display.set_mode((w, h), RESIZABLE)
        self.layout(w, h)

    def cell(self, col: int, row: int) -> tuple[int, int]:
        """Top-left pixel of a board cell, counted on screen (row 0 = top)."""
        return self.ox + col * self.square, self.oy + row * self.square

    def _mouseCell(self):
        """(col, row) of the board cell under the mouse, or None if off the board."""
        mx, my = mouse.get_pos()
        col, row = (mx - self.ox) // self.square, (my - self.oy) // self.square
        return (col, row) if 0 <= col < 8 and 0 <= row < 8 else None

    def _viewSide(self, side: bool) -> bool:
        """Return the effective view side accounting for flip mode."""
        if self.flip:
            return self.whiteTurn if side else not self.whiteTurn
        return side

    def _squarePixel(self, sq, vs):
        """Top-left pixel of a chess square for drawing."""
        r, c = self.new.listPos(sq)
        if not vs:
            r, c = 7 - r, 7 - c
        return self.cell(c, r)

    def _clickedSquare(self, vs):
        """The chess square under the mouse, or None if off the board."""
        found = self._mouseCell()
        if found is None:
            return None
        col, row = found
        if not vs:
            col, row = 7 - col, 7 - row
        return self.new.chessPos(row, col)

    # ── AI ────────────────────────────────────────────────────────────────

    @property
    def whiteTurn(self):
        """Single source of truth for whose turn it is."""
        return self.new.state["whiteTurn"]

    def aiThinking(self) -> bool:
        return self.aiStartedToken == self.aiToken and self.aiToken not in self.aiResults

    def _aiWorker(self, board, history, token):
        self.aiResults[token] = best_move(board, self.ai_depth, history=history)

    def updateAI(self, side: bool):
        """Start the AI on its turn, and play its move once the search is done.
        The search runs in a thread so the window keeps responding."""
        if self.ai_depth == 0 or self.whiteTurn == side:
            return
        if self.aiToken in self.aiResults:
            move = self.aiResults.pop(self.aiToken)
            self.aiResults.clear()  # drop stale results from cancelled searches
            if move:
                self.new.move(move[0], move[1])
            self.aiToken += 1
        elif self.aiStartedToken != self.aiToken:
            self.aiStartedToken = self.aiToken
            # Search a copy, so the real board can be drawn/undone meanwhile;
            # pass the game's positions so the AI knows about repetitions
            threading.Thread(target=self._aiWorker,
                             args=(self.new.copy(), list(self.new.positions), self.aiToken),
                             daemon=True).start()

    def cancelAI(self):
        self.aiToken += 1

    def _isAITurn(self, side: bool) -> bool:
        return self.ai_depth > 0 and self.whiteTurn != side

    # ── Game actions ──────────────────────────────────────────────────────

    def newGame(self):
        self.new = Board()
        self.cancelAI()
        self._clearSelection()
        self.gameEnded, self.gameOverText, self.forcedResult, self.checkedAt = False, None, None, None
        limit = CLOCK_CHOICES[self.clockSetting]
        self.timeLeft = {True: limit, False: limit}
        self.clockAt = {0: dict(self.timeLeft)}
        self.lastMoves = 0

    def endGame(self, headline: str, detail: str, result: str | None = None):
        self.gameEnded = True
        self.gameOverText = (headline, detail)
        self.forcedResult = result
        self._clearSelection()
        self.cancelAI()

    def gameOver(self, whiteWin: bool, isDraw: bool = False):
        """Kept for compatibility: end the game by checkmate or a plain draw."""
        if isDraw:
            self.endGame("Draw", "")
        else:
            self.endGame("White wins" if whiteWin else "Black wins", "by checkmate")

    def undo(self, side: bool) -> bool:
        """Undo one move, or in AI mode back to the player's turn."""
        if not self.new.back():
            return False
        if self._isAITurn(side):
            self.new.back()
        self._resume()
        return True

    def redo(self, side: bool) -> bool:
        """Redo one move, or in AI mode the player's move plus the AI's reply."""
        if not self.new.forward():
            return False
        if self._isAITurn(side):
            self.new.forward()
        self._resume()
        return True

    def _resume(self):
        """After undo/redo the game continues, even if it had ended, with the
        clocks as they were at that point in the game."""
        self.lastMoves = len(self.new.moveLog)
        saved = self.clockAt.get(self.lastMoves)
        if saved:
            self.timeLeft = dict(saved)
        elif self.timeLeft[True] is not None:
            # Before the point a saved game was loaded: times unknown, so start fresh
            limit = CLOCK_CHOICES[self.clockSetting]
            self.timeLeft = {True: limit, False: limit}
        self.cancelAI()
        self._clearSelection()
        self.gameEnded, self.gameOverText, self.forcedResult, self.checkedAt = False, None, None, None

    def toast(self, text: str, ms: int = 2500):
        self.toastText, self.toastUntil = text, time.get_ticks() + ms

    def resign(self):
        if self.gameEnded:
            return
        now = time.get_ticks()
        if now > self.confirmResignUntil:  # ask first, so a stray click can't lose the game
            self.confirmResignUntil = now + 3000
            self.toast("Resign? Press again to confirm", 3000)
            return
        self.confirmResignUntil = 0
        self.toastText = None
        loser = self.side if self.ai_depth > 0 else self.whiteTurn
        winner = "Black" if loser else "White"
        self.endGame(f"{winner} wins", f"{'White' if loser else 'Black'} resigned",
                     '0-1' if loser else '1-0')

    def offerDraw(self):
        if self.gameEnded:
            return
        if self.ai_depth == 0:  # both players are at the same screen
            self.endGame("Draw", "by agreement", '1/2-1/2')
            return
        if accepts_draw(self.new, ai_is_white=not self.side):
            self.endGame("Draw", "by agreement", '1/2-1/2')
        else:
            self.toast("The AI declines the draw")

    def _playerNames(self):
        if self.ai_depth == 0:
            return "White", "Black"
        ai = f"Computer ({AI_NAMES.get(self.ai_depth, self.ai_depth)})"
        return ("Player", ai) if self.side else (ai, "Player")

    def save(self, path: str | None = None):
        path = path or SAVE_FILE
        white, black = self._playerNames()
        try:
            with open(path, 'w') as f:
                f.write(self.new.toPGN(self.forcedResult, white, black))
            self.toast(f"Saved to {os.path.basename(path)}")
        except OSError as e:
            self.toast(f"Couldn't save: {e.strerror}")

    def load(self, path: str | None = None):
        path = path or SAVE_FILE
        if not os.path.exists(path):
            self.toast("No saved game yet - press Save first")
            return
        try:
            with open(path) as f:
                loaded = Board.fromPGN(f.read())
        except (OSError, ValueError) as e:
            self.toast(f"Couldn't load: {e}", 4000)
            return
        self.newGame()
        self.new = loaded
        self.lastMoves = len(loaded.moveLog)
        self.clockAt = {self.lastMoves: dict(self.timeLeft)}
        # A game that was resigned / lost on time ends without mate on the board
        result = loaded.loadedResult
        if result in ('1-0', '0-1', '1/2-1/2') and loaded.result() == '*':
            headline = {"1-0": "White wins", "0-1": "Black wins", "1/2-1/2": "Draw"}[result]
            self.endGame(headline, "result of the saved game", result)
        self.toast(f"Loaded {os.path.basename(path)}")

    def _canMate(self, white: bool) -> bool:
        """Whether one side has enough material to ever give mate (for time-outs)."""
        pieces = [p.upper() for row in self.new.board for p in row
                  if p not in ('0', 'X', 'K', 'k') and p.isupper() == white]
        return any(p in ('P', 'R', 'Q') for p in pieces) or len(pieces) >= 2

    def tickClock(self, dt_ms: int):
        moves = len(self.new.moveLog)
        if moves > self.lastMoves:  # a move was just played: remember both clocks
            self.clockAt[moves] = dict(self.timeLeft)
        self.lastMoves = moves
        turn = self.whiteTurn
        if self.gameEnded or self.timeLeft[turn] is None:
            return
        self.timeLeft[turn] -= dt_ms / 1000
        if self.timeLeft[turn] <= 0:
            self.timeLeft[turn] = 0
            loser, winner = ("White", "Black") if turn else ("Black", "White")
            if self._canMate(not turn):
                self.endGame(f"{winner} wins", f"{loser} ran out of time", '0-1' if turn else '1-0')
            else:  # out of time, but the opponent couldn't have won anyway
                self.endGame("Draw", f"{loser} out of time, no mating material", '1/2-1/2')

    def checkGameOver(self):
        """Look for mate/draw - only when the position changed, since mate
        detection is expensive and would steal CPU from the AI thread."""
        key = (id(self.new), len(self.new.moveLog))
        if self.gameEnded or key == self.checkedAt:
            return
        self.checkedAt = key
        b, toMove = self.new, self.whiteTurn
        if b.isMate(toMove):
            self.endGame("Black wins" if toMove else "White wins", "by checkmate")
        elif b.isDraw(toMove):
            if b.state["repeatedMoves"] >= 100:
                reason = "fifty-move rule"
            elif b.gameDraw:
                reason = "threefold repetition"
            elif b.insufficientMaterial():
                reason = "no mating material"
            else:
                reason = "stalemate"
            self.endGame("Draw", reason)

    # ── Menu ──────────────────────────────────────────────────────────────

    def _menu_button(self, label, y, mx, my, clicked,
                     colour=(255, 255, 255), hoverColour=(230, 230, 230)):
        """Draw a centered menu button, return True if clicked."""
        normal = self.text.render(label, True, colour)
        hover = self.text.render(label, True, hoverColour)
        x = (self.width - normal.get_width()) // 2
        rect = Rect(x, y, normal.get_width() + 10, normal.get_height())
        is_hover = rect.collidepoint(mx, my)
        self.screen.blit(hover if is_hover else normal, (x, y))
        return is_hover and clicked

    def menu(self):
        self.screen.fill(self.white)
        title = self.text.render("Chess", True, (84, 54, 36))
        self.screen.blit(title, ((self.width - title.get_width()) // 2, self.height // 6))

        mx, my = mouse.get_pos()
        clock = CLOCK_CHOICES[self.clockSetting]
        options = [
            ("Play as White" if self.side else "Play as Black", 'side'),   # settings (brown)
            (f"Clock: {clock // 60} min" if clock else "Clock: off", 'clock'),
            ("2 Player", 0),
            ("AI Easy", 1),
            ("AI Medium", 2),
            ("AI Hard", 3),
            ("Quit", -1),
        ]
        y0 = self.height // 6 + title.get_height() * 2
        gap = min(self.square * 3 // 4, (self.height - y0) // len(options))
        for i, (label, action) in enumerate(options):
            # Settings are drawn in brown so they read as switches, not game modes
            colours = ((84, 54, 36), (140, 95, 60)) if action in ('side', 'clock') else ()
            if self._menu_button(label, y0 + i * gap, mx, my, self.click, *colours):
                self.click = False
                if action == 'side':
                    self.side = not self.side
                elif action == 'clock':
                    self.clockSetting = (self.clockSetting + 1) % len(CLOCK_CHOICES)
                elif action == -1:
                    self.running = False
                else:
                    self.ai_depth = action
                    self.newGame()
                    self.m = False

    # ── Board and selection ───────────────────────────────────────────────

    def _clearSelection(self):
        self.promoPending = None
        self.isSelected = False
        self.selectedSquare = ''
        self.tempresult = []
        self.tempattack = []

    def _isCurrentPlayerPiece(self, square: str) -> bool:
        clr = self.new.colour(square)
        return (self.whiteTurn and clr == 1) or (not self.whiteTurn and clr == 2)

    def _promoCells(self, vs):
        """Screen cells of the promotion picker: a column of 4 squares starting
        at the promotion square and running toward the middle of the board."""
        start, end = self.promoPending
        r, c = self.new.listPos(end)
        col, row = (c, r) if vs else (7 - c, 7 - r)
        step = 1 if row < 4 else -1
        white = self.new.colour(start) == 1
        return [(col, row + i * step, p if white else p.lower())
                for i, p in enumerate(self.PROMO_CHOICES)]

    def _promotionPicker(self, vs):
        """Draw the picker; on a click, promote to the chosen piece or cancel."""
        cells = self._promoCells(vs)
        self.screen.blit(self.dim, (self.ox, self.oy))
        under = self._mouseCell()
        for col, row, piece in cells:
            x, y = self.cell(col, row)
            draw.rect(self.screen, (255, 255, 255) if under == (col, row) else (225, 225, 225),
                      (x, y, self.square, self.square), border_radius=self.square // 6)
            self.screen.blit(self.pieceImages[piece], (x + self.cent, y + self.cent))
        if self.click:
            self.click = False
            start, end = self.promoPending
            for col, row, piece in cells:
                if under == (col, row):
                    self.new.move(start, end, promotion=piece.upper())
                    break
            self._clearSelection()  # chose a piece, or clicked away to cancel

    def select(self, side: bool = True):
        vs = self._viewSide(side)
        if self.promoPending:
            self._promotionPicker(vs)
            return

        if self.isSelected and not self._isCurrentPlayerPiece(self.selectedSquare):
            self._clearSelection()

        sq = self._clickedSquare(vs) if self.click else None
        if sq is not None:  # clicks off the board are left for the status bar
            self.click = False
            # Try to move selected piece to clicked square
            if self.isSelected and sq in self.tempresult + self.tempattack:
                if self.new.isPromotion(self.selectedSquare, sq):
                    # Pawn reached the last rank: let the player pick the piece
                    start = self.selectedSquare
                    self._clearSelection()
                    self.promoPending = (start, sq)
                    return
                if self.new.move(self.selectedSquare, sq):
                    self._clearSelection()
                    return
            # Select a new piece or clear
            if self._isCurrentPlayerPiece(sq):
                self.tempresult, self.tempattack = self.new.legalFiltered(sq)
                self.isSelected = True
                self.selectedSquare = sq
            else:
                self._clearSelection()


    def markCheck(self, side: bool = True):
        """Red glow behind a king in check (drawn before the pieces)."""
        vs = self._viewSide(side)
        for isWhite in (True, False):
            if self.new.inCheck(isWhite):
                self.screen.blit(self.checkGlow, self._squarePixel(self.new.locateKing(isWhite), vs))

    def draw_base(self):
        self.screen.fill(self.barColour)  # background around the board when the window is wide
        for col in range(8):
            for row in range(8):
                colour = self.black if (col + row) % 2 else self.white
                draw.rect(self.screen, colour, (*self.cell(col, row), self.square, self.square))

    def draw_board(self, side: bool = True):
        self.draw_base()
        vs = self._viewSide(side)
        if self.new.moveLog:  # tint the from/to squares of the last move
            start, end = self.new.moveLog[-1][:2]
            for sq in (start, end):
                self.screen.blit(self.lastMoveTint, self._squarePixel(sq, vs))
        if self.isSelected:  # selected piece yellow, moves green, captures red
            self.screen.blit(self.selectTint, self._squarePixel(self.selectedSquare, vs))
            for target in self.tempresult:
                self.screen.blit(self.moveTint, self._squarePixel(target, vs))
            for target in self.tempattack:
                self.screen.blit(self.captureTint, self._squarePixel(target, vs))
        self.markCheck(side)  # under the pieces, so the king sits on the glow
        for i, row in enumerate(self.new.board):
            for j, piece in enumerate(row):
                if piece in self.pieceImages:
                    r, c = (i, j) if vs else (7 - i, 7 - j)
                    x, y = self.cell(c, r)
                    self.screen.blit(self.pieceImages[piece], (x + self.cent, y + self.cent))

    def drawGameOver(self):
        if self.gameOverText is None:
            return
        self.screen.blit(self.dim, (self.ox, self.oy))
        headline, detail = self.gameOverText
        big = self.text.render(headline, True, (255, 255, 255))
        cx, cy = self.ox + self.size // 2, self.oy + self.size // 2
        # Dark panel behind the text and buttons so they read clearly over pieces
        panelW = min(self.size - self.square // 2, max(big.get_width(), self.square * 5) + self.square)
        top = cy - big.get_height() - self.square // 3
        bottom = cy + 4 + self.small.get_height() * 2 + self.medium.get_height() + self.square
        panel = Surface((panelW, bottom - top), SRCALPHA)
        draw.rect(panel, (25, 16, 10, 215), panel.get_rect(), border_radius=self.square // 5)
        self.screen.blit(panel, (cx - panelW // 2, top))
        self.screen.blit(big, (cx - big.get_width() // 2, cy - big.get_height()))
        y = cy + 4
        if detail:
            sub = self.small.render(detail, True, (235, 220, 200))
            self.screen.blit(sub, (cx - sub.get_width() // 2, y))
            y += sub.get_height()

        # Buttons: back to the menu, or quit the game
        buttons = [("Menu", self.goToMenu), ("Exit", self.exit)]
        padX, padY, gap = self.square // 4, self.square // 8, self.square // 4
        labels = [self.medium.render(label, True, (240, 225, 200)) for label, _ in buttons]
        widths = [s.get_width() + padX * 2 for s in labels]
        h = labels[0].get_height() + padY * 2
        x = cx - (sum(widths) + gap * (len(buttons) - 1)) // 2
        y += self.square // 3
        mx, my = mouse.get_pos()
        for (label, action), surf, w in zip(buttons, labels, widths):
            rect = Rect(x, y, w, h)
            hover = rect.collidepoint(mx, my)
            draw.rect(self.screen, (110, 78, 52) if hover else (72, 48, 32), rect, border_radius=6)
            draw.rect(self.screen, (150, 110, 75), rect, 2, border_radius=6)
            self.screen.blit(surf, (x + padX, y + padY))
            if hover and self.click:
                self.click = False
                action()
            x += w + gap
        hint = self.small.render("or press left arrow to undo", True, (190, 170, 145))
        self.screen.blit(hint, (cx - hint.get_width() // 2, y + h + self.square // 6))

    def goToMenu(self):
        self.m = True
        self.cancelAI()

    def exit(self):
        self.running = False

    # ── Status bar ────────────────────────────────────────────────────────

    def statusBar(self):
        """Clocks / turn on the left, buttons on the right."""
        y = self.oy + self.size
        draw.rect(self.screen, self.barColour, (0, y, self.width, self.bar))
        pad = self.bar // 3
        mx, my = mouse.get_pos()

        # Buttons, laid out from the right edge
        buttons = [("Load", self.load), ("Save", self.save),
                   ("Draw", self.offerDraw), ("Resign", self.resign)]
        x = self.width - pad
        for label, action in buttons:
            disabled = self.gameEnded and action in (self.offerDraw, self.resign)
            surf = self.small.render(label, True, self.barText)
            w = surf.get_width() + pad
            rect = Rect(x - w, y + 4, w, self.bar - 8)
            hover = rect.collidepoint(mx, my) and not disabled
            draw.rect(self.screen, (95, 66, 45) if hover else (72, 48, 32), rect, border_radius=4)
            surf = self.small.render(label, True, self.barDim if disabled else self.barText)
            self.screen.blit(surf, (rect.x + pad // 2, y + (self.bar - surf.get_height()) // 2))
            if hover and self.click:
                self.click = False
                action()
            x -= w + pad // 2
        buttonsLeft = x

        # Left side: clocks if on, otherwise whose turn it is
        if self.timeLeft[True] is not None:
            parts = [(f"W {formatTime(self.timeLeft[True])}", self.whiteTurn),
                     (f"B {formatTime(self.timeLeft[False])}", not self.whiteTurn)]
        elif self.gameEnded:
            parts = [(self.gameOverText[0] if self.gameOverText else "Game over", True)]
        elif self.aiThinking():
            parts = [("AI thinking...", True)]
        else:
            parts = [("White to move" if self.whiteTurn else "Black to move", True)]
        x = pad
        for text, active in parts:
            surf = self._renderText(text, (255, 255, 255) if active and not self.gameEnded else self.barDim)
            if x + surf.get_width() > buttonsLeft:  # too narrow: skip rather than overlap
                break
            self.screen.blit(surf, (x, y + (self.bar - surf.get_height()) // 2))
            x += surf.get_width() + pad * 2

    def _renderText(self, text, colour):
        """Render status-bar text. The pixel font has no ':' glyph, so colons
        (in clock times) are drawn as two small square dots instead."""
        if ':' not in text:
            return self.small.render(text, True, colour)
        parts = [self.small.render(t, True, colour) for t in text.split(':')]
        h = max(s.get_height() for s in parts)
        dot = max(2, h // 8)
        gapW = dot * 3
        surf = Surface((sum(s.get_width() for s in parts) + gapW * (len(parts) - 1), h), SRCALPHA)
        x = 0
        for i, s in enumerate(parts):
            surf.blit(s, (x, 0))
            x += s.get_width()
            if i < len(parts) - 1:
                for dy in (h * 3 // 10, h * 6 // 10):
                    draw.rect(surf, colour, (x + dot, dy, dot, dot))
                x += gapW
        return surf

    def drawToast(self):
        if not self.toastText or time.get_ticks() > self.toastUntil:
            return
        surf = self.small.render(self.toastText, True, (255, 255, 255))
        w, h = surf.get_width() + 24, surf.get_height() + 14
        x = self.ox + (self.size - w) // 2
        y = self.oy + self.size - h - 10
        box = Surface((w, h), SRCALPHA)
        draw.rect(box, (20, 14, 10, 215), (0, 0, w, h), border_radius=8)
        self.screen.blit(box, (x, y))
        self.screen.blit(surf, (x + 12, y + 7))

    def updateCaption(self):
        """Show the latest moves in the window title."""
        if self.m:
            text = "Chess"
        else:
            moves = self.new.moveText().split(' ')
            recent = ' '.join(moves[-9:])  # last few moves fit in the title bar
            text = f"Chess  |  {recent}" if recent else "Chess"
        if text != self.caption:
            display.set_caption(text)
            self.caption = text

    # ── Main loop ─────────────────────────────────────────────────────────

    def handleEvents(self):
        side = self.side
        for e in event.get():
            if e.type == QUIT:
                self.running = False
            elif e.type == VIDEORESIZE:
                self.resize(e.w, e.h)
            elif e.type == MOUSEBUTTONDOWN and e.button == 3:
                self._clearSelection()
            elif e.type == KEYDOWN and e.key == K_q:
                self.goToMenu()
            elif e.type == KEYDOWN and not self.m:
                if e.key == K_LEFT:
                    self.undo(side)
                elif e.key == K_RIGHT:
                    self.redo(side)
                elif e.key == K_r:
                    self.resign()
                elif e.key == K_d:
                    self.offerDraw()
                elif e.key == K_s:
                    self.save()
                elif e.key == K_l:
                    self.load()

    def frame(self, dt_ms: int = 16):
        """One frame: handle input, run the game, draw everything."""
        pressed = mouse.get_pressed()[0]
        self.click = pressed and not self.mbhold  # only a new press counts
        self.mbhold = pressed
        self.handleEvents()
        side = self.side
        if self.m:
            self.menu()
        else:
            self.tickClock(dt_ms)
            self.draw_board(side)
            if not self.gameEnded:
                if self._isAITurn(side):
                    self.updateAI(side)  # non-blocking: thinks in a background thread
                else:
                    self.select(side)
            self.checkGameOver()
            if self.gameEnded:
                self.drawGameOver()
            self.statusBar()
            self.drawToast()
        self.updateCaption()
        display.flip()


def main():
    g1 = play(True, flip=False, ai_depth=0)  # the menu sets side and AI level
    clock = time.Clock()
    while g1.running:
        dt = clock.tick(60)  # cap at 60 FPS so the loop doesn't max out a CPU core
        g1.frame(dt)
    quit()


if __name__ == "__main__":
    main()
