#!/usr/bin/env python3
"""Chess with a pygame window: menu, AI opponent, clock, save/load."""
import asyncio
import os
import random
import sys
import threading
from game import Board
import math
import ai
import engine_web
from ai import best_move, accepts_draw, AIMove, NATIVE_LEVELS
from review import (review_moves, iter_review, iter_review_remote, accuracy, summary, eval_text,
                    win_percent, COLOURS, LABELS)
import savegames as sg
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')  # no "Hello from pygame" line
# Import pygame's parts by name: "from pygame import *" leaves some of them
# out in the browser build (pygbag), where the game then crashed on init()
import pygame
from pygame import display, draw, event, font, image, mouse, time, transform, Rect, Surface
from pygame.locals import (
    QUIT, KEYDOWN, MOUSEBUTTONDOWN, MOUSEWHEEL, VIDEORESIZE, RESIZABLE, SRCALPHA,
    K_LEFT, K_RIGHT, K_UP, K_DOWN, K_HOME, K_END, K_SPACE, K_RETURN, K_KP_ENTER,
    K_ESCAPE, K_DELETE, K_q, K_r, K_d, K_s, K_l, K_f,
)

# Where the images/font are: next to this file normally, or - inside a
# PyInstaller .exe - in the temporary folder the exe unpacks itself into
HERE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
# Running in a web browser (pygbag)? There, Python can't start threads, and
# quitting would just freeze the page.
WEB = sys.platform == 'emscripten'
THREADS = not WEB
# Saved games: next to the program normally; next to the .exe / Linux app when
# built (the unpack folder is deleted on exit); in Documents for the Mac .app,
# since files inside an app bundle aren't meant to be written to
if not getattr(sys, 'frozen', False):
    SAVE_DIR = HERE
elif sys.platform == 'darwin':
    SAVE_DIR = os.path.join(os.path.expanduser('~'), 'Documents')
else:
    SAVE_DIR = os.path.dirname(sys.executable)
CLOCK_CHOICES = [None, 5 * 60, 10 * 60]  # seconds per side; None = no clock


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


class PixelFont:
    """The game's pixel font, drawn so its squares always join up.

    The font builds letters from squares 1/10 of the text height. At sizes
    that aren't a multiple of 10 the squares don't land on whole pixels and
    thin gaps show through the letters. So: sizes of 20 and up snap to the
    nearest multiple of 10, and smaller text is drawn at size 10 (one pixel
    per square) and scaled up without smoothing."""
    GRID = 10
    _fonts = {}  # (path, size) -> pygame Font, shared between instances

    def __init__(self, path: str, size: int):
        if size >= 2 * self.GRID:
            native = max(2, round(size / self.GRID)) * self.GRID
            self.scale = 1.0
        else:
            native = self.GRID
            self.scale = max(1.0, size / self.GRID)
        key = (path, native)
        if key not in PixelFont._fonts:
            PixelFont._fonts[key] = font.Font(path, native)
        self.font = PixelFont._fonts[key]

    def _scaled(self, n: int) -> int:
        return max(1, round(n * self.scale))

    def render(self, text, antialias, colour):
        surf = self.font.render(text, False, colour)  # never smoothed
        if self.scale == 1.0:
            return surf
        return transform.scale(surf, (self._scaled(surf.get_width()), self._scaled(surf.get_height())))

    def size(self, text):
        w, h = self.font.size(text)
        return self._scaled(w), self._scaled(h)

    def get_height(self):
        return self._scaled(self.font.get_height())


def formatTime(seconds: float) -> str:
    seconds = max(0, int(seconds + 0.999))  # round up: show 0:00 only when it's really out
    return f"{seconds // 60}:{seconds % 60:02d}"


class play:
    white, black = (230,196,146),(84,54,36)
    barColour, barText, barDim = (52, 34, 22), (240, 225, 200), (150, 125, 100)
    PROMO_CHOICES = ['Q', 'N', 'R', 'B']

    def __init__(self, side: bool = True, size: int = 600, flip: bool = False, ai_depth: int = 0):
        pygame.init()
        display.set_caption("Chess")
        iconPath = os.path.join(HERE, 'style', 'icon.png')
        if os.path.exists(iconPath):
            display.set_icon(image.load(iconPath))  # window / taskbar icon
        self.new = Board()
        self.flip = flip
        self.m = True            # True while the menu is showing
        self.side = side         # the colour you play (shown at the bottom)
        # The computer opponent: on or off, and its level on the dial (1-10)
        self.ai_level = ai.DEFAULT_LEVEL
        self.ai_depth = ai_depth  # 0 = no AI; 1-3 = the older Easy/Medium/Hard (sets the level)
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
        self.searchMs = 0  # browser: AI thinking time already charged to its clock
        self.aiRemote = None  # browser: (token, handle) of a search running in the Web Worker
        self.caption = None

        # Game review: the moves under review, their grades (filled in by a
        # background thread), and playback state
        self.reviewing = False
        self.reviewMoves = []
        self.reviewResults = []
        self.reviewToken = 0
        self.reviewResultText = ''
        self.reviewPlaying = False
        self.reviewTimer = 0
        self.reviewSteps = None  # browser: the analysis, advanced one move per frame

        # Saved games: the file this game saves to, and the browser screen
        self.saveFile = None
        self.browsing = False
        self.saves = []          # SaveInfo list, newest first
        self.saveSel = 0         # selected row
        self.saveScroll = 0      # first visible row
        self.confirmDelete = (None, 0)  # (path, until ms) armed by a first Delete press
        self.saveButtons, self.saveRows = {}, {}
        self.menuButtons = {}
        # Menu background: a demo game the AI plays against itself
        self.demo = Board()
        self.demoTimer = 0
        self.saveButtonsTop = 0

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
        self.text = PixelFont(self.fontPath, max(12, self.square // 2))
        self.small = PixelFont(self.fontPath, max(10, self.bar * 9 // 20))
        self.medium = PixelFont(self.fontPath, max(12, self.square * 3 // 10))
        self.badgeFont = PixelFont(self.fontPath, max(8, self.square * 11 // 50))
        self.titleFont = PixelFont(self.fontPath, max(24, self.square))
        self._makeMenuBackground(w, h)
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

    def fitBrowser(self):
        """Browser only: keep the game exactly as big as the page it is shown in.

        The resize events a browser sends can carry sizes with a different shape from the
        page, which left grey bars beside the game. So read the page's size directly, draw
        at that size, and stretch the canvas over the whole page."""
        import platform
        window = getattr(platform, 'window', None)  # only there in a real browser
        if window is None:
            return
        w, h = int(window.innerWidth), int(window.innerHeight)
        if w < 160 or h < 180:  # the page is hidden or not laid out yet
            return
        if (w, h) != self.screen.get_size():
            self.screen = display.set_mode((w, h), RESIZABLE)
            self.layout(w, h)
        style = window.canvas.style
        if style.width != f"{w}px" or style.height != f"{h}px":
            style.width, style.height = f"{w}px", f"{h}px"

    def cell(self, col: int, row: int) -> tuple[int, int]:
        """Top-left pixel of a board cell, counted on screen (row 0 = top)."""
        return self.ox + col * self.square, self.oy + row * self.square

    def _mouseCell(self):
        """(col, row) of the board cell under the mouse, or None if off the board."""
        mx, my = mouse.get_pos()
        col, row = (mx - self.ox) // self.square, (my - self.oy) // self.square
        return (col, row) if 0 <= col < 8 and 0 <= row < 8 else None

    def _viewSide(self, side: bool) -> bool:
        """Which colour is at the bottom of the board. With Flip board on, in a
        two-player game, it's whoever is to move (not during a review)."""
        if self.flip and self.ai_depth == 0 and not self.reviewing:
            return self.whiteTurn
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
    def ai_depth(self) -> int:
        """0 when there is no computer opponent; otherwise 1, 2 or 3 for an
        Easy, Medium or Hard level (the dial's exact level is ai_level)."""
        return ai.LEVELS[self.ai_level]['python'] if self.aiOn else 0

    @ai_depth.setter
    def ai_depth(self, depth: int):
        self.aiOn = depth > 0
        if depth > 0 and ai.LEVELS[self.ai_level]['python'] != depth:
            self.ai_level = ai.LEVEL_FOR_DEPTH.get(depth, ai.DEFAULT_LEVEL)

    def setLevel(self, level: int):
        self.ai_level = max(ai.MIN_LEVEL, min(ai.MAX_LEVEL, int(level)))

    @property
    def whiteTurn(self):
        """Single source of truth for whose turn it is."""
        return self.new.state["whiteTurn"]

    def aiThinking(self) -> bool:
        return self.aiStartedToken == self.aiToken and self.aiToken not in self.aiResults

    def _moveList(self):
        """The game so far as (start, end, promotion), for the C++ engine."""
        return [(s, e, promo) for s, e, _, promo in self.new.moveLog]

    def _aiWorker(self, board, history, moves, token):
        self.aiResults[token] = best_move(board, level=self.ai_level, history=history, moves=moves)

    def updateAI(self, side: bool):
        """Start the AI on its turn, and play its move once the search is done.
        On the desktop the search runs in a thread so the window keeps
        responding. In the browser there are no threads: the C++ engine runs
        in a Web Worker and is asked each frame whether it has answered; if
        the page has no engine, the Python AI searches on the next frame
        (after the player's move and "AI thinking..." are on screen)."""
        if self.ai_depth == 0 or self.whiteTurn == side:
            return
        if self.aiToken in self.aiResults:
            move = self.aiResults.pop(self.aiToken)
            self.aiResults.clear()  # drop stale results from cancelled searches
            if move:
                # The C++ engine may choose to promote to something other than a queen
                self.new.move(move[0], move[1], promotion=getattr(move, 'promotion', 'Q'))
            self.aiToken += 1
        elif self.aiStartedToken != self.aiToken:
            self.aiStartedToken = self.aiToken
            # Search a copy, so the real board can be drawn/undone meanwhile;
            # pass the game's positions so the AI knows about repetitions
            if THREADS:
                threading.Thread(target=self._aiWorker,
                                 args=(self.new.copy(), list(self.new.positions),
                                       self._moveList(), self.aiToken),
                                 daemon=True).start()
            elif engine_web.ready():
                handle = engine_web.request(self._moveList(), self.new.toFEN(),
                                            seed=random.getrandbits(32), **ai.native_limits(self.ai_level))
                self.aiRemote = (self.aiToken, handle) if handle is not None else None
        elif not THREADS and self.aiRemote and self.aiRemote[0] == self.aiToken:
            # Waiting for the Web Worker; frames (and the AI's clock) keep running
            answer = engine_web.poll(self.aiRemote[1])
            if answer is not None:
                self.aiRemote = None
                if answer.get('ok'):
                    self.aiResults[self.aiToken] = (AIMove(answer['start'], answer['end'], answer['promotion'])
                                                    if answer['start'] else None)
                    self.updateAI(side)  # play it right away
                # not ok: aiRemote is cleared, so the Python AI takes over next frame
        elif not THREADS:
            # The whole search happens inside this frame. Charge it to the AI's
            # clock now, while it's still the AI's turn; otherwise the next
            # frame's long dt would come off the player's clock instead.
            started = time.get_ticks()
            self._aiWorker(self.new.copy(), list(self.new.positions), self._moveList(), self.aiToken)
            spent = time.get_ticks() - started
            self.tickClock(spent)
            self.searchMs += spent
            if not self.gameEnded:  # the AI may just have run out of time
                self.updateAI(side)  # play it right away

    def cancelAI(self):
        self.aiToken += 1
        self.aiRemote = None  # a late answer from the worker is simply never asked for

    def _isAITurn(self, side: bool) -> bool:
        return self.ai_depth > 0 and self.whiteTurn != side

    # ── Game actions ──────────────────────────────────────────────────────

    def newGame(self):
        self.stopReview()
        self.saveFile = None  # a new game saves to a new file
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
        computer = f"Computer (level {self.ai_level})"
        return ("Player", computer) if self.side else (computer, "Player")

    def save(self):
        """Save this game. The first save makes a new file in the saved-games
        list; saving again later updates that same file."""
        white, black = self._playerNames()
        clocks = (self.timeLeft[True], self.timeLeft[False])
        limit = CLOCK_CHOICES[self.clockSetting] if clocks[0] is not None else None
        try:
            self.saveFile = sg.save_game(SAVE_DIR, self.new, self.saveFile, self.forcedResult,
                                         white, black, self.ai_depth, self.side, limit, clocks,
                                         level=self.ai_level)
            self.toast("Game saved")
        except OSError as e:
            self.toast(f"Couldn't save: {e.strerror}")

    def load(self, path: str | None = None):
        """Continue a saved game: from path, or pick one in the Saved Games screen."""
        if path is None:
            self.openSaves()
            return
        try:
            self.continueSave(sg.read_info(path))
        except (OSError, UnicodeDecodeError) as e:
            self.toast(f"Couldn't load: {e}", 4000)

    def continueSave(self, info):
        """Resume a saved game with its AI level, side and clocks."""
        if info is None:
            return
        try:
            loaded, info = sg.load_game(info.path)
        except (OSError, ValueError) as e:
            self.toast(f"Couldn't load: {e}", 4000)
            return
        self.ai_depth, self.side = info.mode, info.playerWhite
        if info.level:
            self.setLevel(info.level)
        if info.timeControl in CLOCK_CHOICES:
            self.clockSetting = CLOCK_CHOICES.index(info.timeControl)
        self.newGame()
        self.new = loaded
        self.saveFile = info.path
        clocks = info.clocks
        self.timeLeft = {True: clocks[0], False: clocks[1]} if clocks else {True: None, False: None}
        self.lastMoves = len(loaded.moveLog)
        self.clockAt = {self.lastMoves: dict(self.timeLeft)}
        self.browsing, self.m = False, False
        # A game that was resigned / lost on time ends without mate on the board
        result = loaded.loadedResult
        if result in ('1-0', '0-1', '1/2-1/2') and loaded.result() == '*':
            headline = {"1-0": "White wins", "0-1": "Black wins", "1/2-1/2": "Draw"}[result]
            self.endGame(headline, "result of the saved game", result)
        self.toast("Game loaded")

    # ── Saved games screen ────────────────────────────────────────────────

    def openSaves(self):
        self.browsing = True
        self.refreshSaves()
        self.saveSel, self.saveScroll = 0, 0

    def refreshSaves(self):
        try:
            self.saves = sg.list_saves(SAVE_DIR)
        except OSError as e:
            self.saves = []
            self.toast(f"Couldn't read saved games: {e.strerror}")
        self.saveSel = max(0, min(self.saveSel, len(self.saves) - 1))

    def closeSaves(self):
        self.browsing = False

    def _selectedSave(self):
        return self.saves[self.saveSel] if 0 <= self.saveSel < len(self.saves) else None

    def reviewSave(self, info=None):
        info = info or self._selectedSave()
        if not info:
            return
        try:
            loaded, info = sg.load_game(info.path)
        except (OSError, ValueError) as e:
            self.toast(f"Couldn't load: {e}", 4000)
            return
        result = loaded.result()
        if result == '*' and loaded.loadedResult:
            result = loaded.loadedResult
        self.browsing = False
        self.startReview([(s, e, p) for s, e, _, p in loaded.moveLog], result)

    def deleteSave(self, info=None):
        """Delete the selected save - the first press asks for confirmation."""
        info = info or self._selectedSave()
        if not info:
            return
        now = time.get_ticks()
        armedPath, until = self.confirmDelete
        if armedPath != info.path or now > until:
            self.confirmDelete = (info.path, now + 3000)
            self.toast("Press Delete again to delete this game", 3000)
            return
        self.confirmDelete = (None, 0)
        try:
            sg.delete_save(info.path)
            if self.saveFile == info.path:
                self.saveFile = None  # the current game will save to a new file
            self.toast("Game deleted")
        except OSError as e:
            self.toast(f"Couldn't delete: {e.strerror}")
        self.refreshSaves()

    def moveSaveSelection(self, step: int):
        if self.saves:
            self.saveSel = max(0, min(len(self.saves) - 1, self.saveSel + step))

    @staticmethod
    def _plain(text: str) -> str:
        """Drop characters the pixel font can't draw."""
        return text.replace('(', '').replace(')', '').replace(',', ' -')

    def drawSaves(self):
        """List of saved games: when, who, how far, result - and what to do with one."""
        self.screen.fill(self.white)
        brown, light = (84, 54, 36), (240, 225, 200)
        pad = max(10, self.width // 40)
        title = self.text.render("Saved Games", False, brown)
        self.screen.blit(title, ((self.width - title.get_width()) // 2, pad))
        top = pad * 2 + title.get_height()
        mx, my = mouse.get_pos()

        # Buttons along the bottom
        selected = self._selectedSave()
        armed = selected is not None and self.confirmDelete[0] == selected.path \
            and time.get_ticks() < self.confirmDelete[1]
        buttons = [("Continue", lambda: self.continueSave(self._selectedSave()), True),
                   ("Review", self.reviewSave, True),
                   ("Confirm" if armed else "Delete", self.deleteSave, True),
                   ("Back", self.closeSaves, False)]
        bpad, gap = self.square // 5, self.square // 5
        for f in (self.medium, self.small):  # smaller text if the buttons don't fit
            surfs = [f.render(b[0], False, light) for b in buttons]
            widths = [s.get_width() + bpad * 2 for s in surfs]
            if sum(widths) + gap * (len(buttons) - 1) <= self.width - pad * 2:
                break
            bpad, gap = max(6, bpad // 2), max(6, gap // 2)
        bh = surfs[0].get_height() + bpad
        bx = (self.width - sum(widths) - gap * (len(buttons) - 1)) // 2
        by = self.height - pad - bh
        self.saveButtonsTop = by  # messages are shown just above the buttons
        self.saveButtons = {}  # label -> rect, for tests
        for (label, action, needsSave), surf, w in zip(buttons, surfs, widths):
            disabled = needsSave and not self.saves
            rect = Rect(bx, by, w, bh)
            self.saveButtons[label] = rect
            hover = rect.collidepoint(mx, my) and not disabled
            fill = (150, 60, 45) if label == "Confirm" else (110, 78, 52) if hover else brown
            draw.rect(self.screen, (190, 170, 145) if disabled else fill, rect, border_radius=6)
            self.screen.blit(surf, (bx + bpad, by + bpad // 2))
            if hover and self.click:
                self.click = False
                action()
            bx += w + gap

        # The list
        listTop, listBottom = top, by - pad
        rowH = self.small.get_height() * 2 + 18
        visible = max(1, (listBottom - listTop) // rowH)
        self.saveRows = {}  # index -> rect, for tests
        if not self.saves:
            y = listTop + rowH
            for line in ("No saved games yet", "Press S during a game to save"):
                msg = self.small.render(line, False, brown)
                self.screen.blit(msg, ((self.width - msg.get_width()) // 2, y))
                y += msg.get_height() + 8
            return
        # keep the selection on screen
        self.saveScroll = max(0, min(self.saveScroll, len(self.saves) - visible))
        if self.saveSel < self.saveScroll:
            self.saveScroll = self.saveSel
        elif self.saveSel >= self.saveScroll + visible:
            self.saveScroll = self.saveSel - visible + 1
        for row, info in enumerate(self.saves[self.saveScroll:self.saveScroll + visible]):
            i = self.saveScroll + row
            rect = Rect(pad, listTop + row * rowH, self.width - pad * 2, rowH - 6)
            self.saveRows[i] = rect
            hover = rect.collidepoint(mx, my)
            isSelected = i == self.saveSel
            draw.rect(self.screen, (255, 244, 220) if isSelected else (246, 232, 205) if hover else (238, 218, 182),
                      rect, border_radius=6)
            if isSelected:
                draw.rect(self.screen, brown, rect, 2, border_radius=6)
            if hover and self.click:
                self.click = False
                self.saveSel = i
            when = info.saved.strftime("%d %b %Y  %H:%M")
            self.screen.blit(self._renderText(when, brown), (rect.x + 10, rect.y + 6))
            res = self.small.render(info.resultText(), False,
                                    (60, 120, 40) if info.result == '*' else brown)
            self.screen.blit(res, (rect.right - 10 - res.get_width(), rect.y + 6))
            desc = self.small.render(self._plain(info.describe()), False, (130, 100, 75))
            self.screen.blit(desc, (rect.x + 10, rect.y + 8 + self.small.get_height()))
        if len(self.saves) > visible:  # simple scrollbar
            trackH = visible * rowH
            barH = max(20, trackH * visible // len(self.saves))
            barY = listTop + (trackH - barH) * self.saveScroll // max(1, len(self.saves) - visible)
            draw.rect(self.screen, (190, 170, 145), (self.width - pad // 2 - 3, barY, 4, barH), border_radius=2)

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
        normal = self.text.render(label, False, colour)
        hover = self.text.render(label, False, hoverColour)
        x = (self.width - normal.get_width()) // 2
        rect = Rect(x, y, normal.get_width() + 10, normal.get_height())
        is_hover = rect.collidepoint(mx, my)
        self.screen.blit(hover if is_hover else normal, (x, y))
        return is_hover and clicked

    def _makeMenuBackground(self, w, h):
        """Big board filling the window, and a shade that darkens toward the
        lower right so the menu text stands out."""
        import math
        self.menuSquare = math.ceil(max(w, h) / 8)
        size = self.menuSquare * 4 // 5
        names = {'P': 'pawn', 'R': 'rook', 'B': 'bishop', 'Q': 'queen', 'N': 'knight', 'K': 'king'}
        self.menuPieces = {}
        for letter, name in names.items():
            self.menuPieces[letter] = transform.scale(self.rawImages[name], (size, size))
            self.menuPieces[letter.lower()] = transform.scale(self.rawImages[name + '1'], (size, size))
        self.menuShade = Surface((w, h), SRCALPHA)
        for x in range(w):  # darker toward the right...
            draw.line(self.menuShade, (15, 9, 5, int(95 + 120 * (x / w) ** 1.6)), (x, 0), (x, h))
        bottom = Surface((w, h), SRCALPHA)
        for y in range(h):  # ...and toward the bottom
            draw.line(bottom, (15, 9, 5, int(90 * (y / h) ** 2)), (0, y), (w, y))
        self.menuShade.blit(bottom, (0, 0))

    def _drawMenuBackground(self, dt_ms):
        """The demo game: the Easy AI plays itself, one move a second."""
        self.demoTimer += dt_ms
        if self.demoTimer >= 1100:
            self.demoTimer = 0
            over = self.demo.result() != '*' or len(self.demo.moveLog) >= 120
            move = None if over else best_move(self.demo, 1)
            if move:
                self.demo.move(*move)
            else:
                self.demo = Board()  # game finished: start a new one
        sq = self.menuSquare
        ox, oy = (self.width - sq * 8) // 2, (self.height - sq * 8) // 2
        last = self.demo.moveLog[-1][:2] if self.demo.moveLog else ()
        cent = (sq - sq * 4 // 5) // 2
        for r in range(8):
            for c in range(8):
                x, y = ox + c * sq, oy + r * sq
                draw.rect(self.screen, self.black if (r + c) % 2 else self.white, (x, y, sq, sq))
                if self.demo.chessPos(r, c) in last:
                    tint = Surface((sq, sq), SRCALPHA)
                    tint.fill((255, 255, 51, 90))
                    self.screen.blit(tint, (x, y))
                piece = self.demo.board[r][c]
                if piece in self.menuPieces:
                    self.screen.blit(self.menuPieces[piece], (x + cent, y + cent))
        self.screen.blit(self.menuShade, (0, 0))

    def _shadowText(self, fnt, text, colour, pos):
        x, y = pos
        self.screen.blit(fnt.render(text, False, (10, 6, 3)), (x + 3, y + 3))
        surf = fnt.render(text, False, colour)
        self.screen.blit(surf, (x, y))
        return surf

    def _cornerButton(self, label, right, y, mx, my):
        """Right-aligned menu item; on hover it turns gold and slides left
        with a little arrow. Returns True when clicked."""
        w, h = self.text.size(label)
        hit = Rect(right - w - h, y, w + h, h)
        hover = hit.collidepoint(mx, my)
        x = right - w - (h // 3 if hover else 0)
        self._shadowText(self.text, label, (255, 205, 80) if hover else (245, 235, 220), (x, y))
        if hover:
            a = h // 4
            draw.polygon(self.screen, (255, 205, 80),
                         [(x - a * 2, y + h // 2 - a), (x - a * 2, y + h // 2 + a), (x - a // 2, y + h // 2)])
        self.menuButtons[label] = hit
        return hover and self.click

    def menu(self, dt_ms: int = 16):
        self._drawMenuBackground(dt_ms)
        margin = max(16, self.width // 22)
        mx, my = mouse.get_pos()
        self.menuButtons = {}  # label -> rect, for tests

        # Title, top left
        title = self._shadowText(self.titleFont, "Chess", (255, 240, 215), (margin, margin))
        self._shadowText(self.small, "Play the AI - review your games", (225, 205, 175),
                         (margin + 4, margin + title.get_height() + 4))

        # Main buttons, stacked up from the lower right corner
        options = [("Play AI", 'ai'), ("2 Player", '2p'),
                   ("Saved Games", 'saves')] + ([] if WEB else [("Quit", -1)])
        lineH = self.text.get_height()
        gap = min(lineH * 13 // 10, (self.height - margin * 3 - title.get_height()) // len(options))
        y = self.height - margin - lineH - gap * (len(options) - 1)
        for label, action in options:
            if self._cornerButton(label, self.width - margin, y, mx, my):
                self.click = False
                if action == -1:
                    self.running = False
                elif action == 'saves':
                    self.openSaves()
                else:
                    self.aiOn = action == 'ai'   # at the level the dial shows
                    self.newGame()
                    self.m = False
            y += gap

        # Settings, lower left: small switches you click to change
        clock = CLOCK_CHOICES[self.clockSetting]
        settings = [("Play as White" if self.side else "Play as Black", 'side'),
                    (f"Clock: {clock // 60} min" if clock else "Clock: off", 'clock'),
                    ("Flip board: on" if self.flip else "Flip board: off", 'flip')]
        y = self.height - margin
        mainButtons = list(self.menuButtons.values())
        for label, action in reversed(settings):
            text = self._renderText(label, (245, 235, 220))
            pad = text.get_height() // 2
            rect = Rect(margin, y - text.get_height() - pad * 2, text.get_width() + pad * 2,
                        text.get_height() + pad)
            # A wide game-mode button (e.g. "Saved Games") can reach this far left:
            # move the switch up until it's clear of it
            while rect.y > 0 and rect.inflate(pad * 2, 0).collidelist(mainButtons) != -1:
                rect.y -= 4
            hover = rect.collidepoint(mx, my)
            pill = Surface(rect.size, SRCALPHA)
            draw.rect(pill, (255, 205, 80, 70) if hover else (0, 0, 0, 110), pill.get_rect(),
                      border_radius=rect.height // 2)
            self.screen.blit(pill, rect.topleft)
            self.screen.blit(text, (rect.x + pad, rect.y + pad // 2))
            self.menuButtons[label] = rect
            if hover and self.click:
                self.click = False
                if action == 'side':
                    self.side = not self.side
                elif action == 'flip':
                    self.flip = not self.flip
                else:
                    self.clockSetting = (self.clockSetting + 1) % len(CLOCK_CHOICES)
            y = rect.y - pad // 2
        self._levelDial(margin, y, mx, my)

    def _levelDial(self, left: int, bottom: int, mx: int, my: int):
        """The AI difficulty dial: a knob with ten marks, 1 (bottom left) round
        to 10 (bottom right). Click or drag around it to turn it; the mouse
        wheel and the left/right arrow keys turn it a step."""
        r = max(26, self.square * 11 // 20)
        cx, cy = left + r + 6, bottom - r - 10
        gold, pale, dark = (255, 205, 80), (245, 235, 220), (20, 13, 8)

        def angle(level):  # 225 degrees (bottom left) clockwise round to -45 (bottom right)
            return math.radians(225 - (level - 1) * 270 / (ai.MAX_LEVEL - 1))

        rect = Rect(cx - r - 8, cy - r - 8, 2 * r + 16, 2 * r + 16)
        self.menuButtons['AI level'] = rect
        self.dialMarks = {}  # level -> point on the rim, for tests
        hover = math.hypot(mx - cx, my - cy) <= r + 10
        # Turn it: point at the mark nearest the mouse while the button is down
        if hover and mouse.get_pressed()[0] and math.hypot(mx - cx, my - cy) > r * 0.25:
            pointed = math.atan2(cy - my, mx - cx)
            self.setLevel(min(range(ai.MIN_LEVEL, ai.MAX_LEVEL + 1),
                              key=lambda lv: abs(math.atan2(math.sin(pointed - angle(lv)),
                                                            math.cos(pointed - angle(lv))))))
            self.click = False

        disc = Surface((rect.w, rect.h), SRCALPHA)
        draw.circle(disc, (0, 0, 0, 150), (rect.w // 2, rect.h // 2), r + 8)
        self.screen.blit(disc, rect.topleft)
        draw.circle(self.screen, (120, 85, 55) if hover else (95, 66, 45), (cx, cy), r * 7 // 10)
        draw.circle(self.screen, dark, (cx, cy), r * 7 // 10, 2)
        for level in range(ai.MIN_LEVEL, ai.MAX_LEVEL + 1):
            a = angle(level)
            x, y = cx + math.cos(a) * r, cy - math.sin(a) * r
            self.dialMarks[level] = (round(x), round(y))
            lit = level <= self.ai_level
            draw.circle(self.screen, gold if lit else (110, 95, 80), (round(x), round(y)),
                        max(3, r // 9) if level == self.ai_level else max(2, r // 13))
        a = angle(self.ai_level)  # the pointer
        draw.line(self.screen, gold, (cx, cy), (round(cx + math.cos(a) * r * 0.62), round(cy - math.sin(a) * r * 0.62)),
                  max(3, r // 9))
        draw.circle(self.screen, dark, (cx, cy), max(3, r // 8))

        tx = rect.right + 6
        self._shadowText(self.small, "AI level", (225, 205, 175), (tx, cy - self.medium.get_height()))
        self._shadowText(self.medium, f"{self.ai_level} {ai.level_name(self.ai_level)}", pale, (tx, cy))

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
        big = self.text.render(headline, False, (255, 255, 255))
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
            sub = self.small.render(detail, False, (235, 220, 200))
            self.screen.blit(sub, (cx - sub.get_width() // 2, y))
            y += sub.get_height()

        # Buttons: review the game, back to the menu, or quit
        buttons = [("Review", self.reviewCurrent), ("Menu", self.goToMenu)]
        if not WEB:  # in a browser tab, "exit" would just freeze the page
            buttons.append(("Exit", self.exit))
        padX, padY, gap = self.square // 4, self.square // 8, self.square // 4
        labels = [self.medium.render(label, False, (240, 225, 200)) for label, _ in buttons]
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
        hint = self.small.render("or press left arrow to undo", False, (190, 170, 145))
        self.screen.blit(hint, (cx - hint.get_width() // 2, y + h + self.square // 6))

    def goToMenu(self):
        self.m = True
        self.browsing = False
        self.cancelAI()
        self.stopReview()

    def exit(self):
        self.running = False

    # ── Game review ───────────────────────────────────────────────────────

    def reviewCurrent(self):
        """Review the game that just ended."""
        moves = [(s, e, p) for s, e, _, p in self.new.moveLog]
        self.startReview(moves, self.forcedResult or self.new.result())

    def startReview(self, moves, result='*'):
        """Show a game move by move, grading every move in the background."""
        self.cancelAI()
        self._clearSelection()
        board = Board()
        for s, e, p in moves:
            board.move(s, e, False, p)
        while board.back():  # start at the beginning; forward() replays
            pass
        self.new = board
        self.m = False
        self.gameEnded, self.gameOverText = False, None
        self.reviewing = True
        self.reviewMoves = moves
        self.reviewResults = []
        self.reviewResultText = result
        self.reviewPlaying = False
        self.reviewTimer = 0
        self.reviewToken += 1
        token = self.reviewToken

        def keep(done, total, review):
            if token == self.reviewToken:  # ignore a review that was abandoned
                self.reviewResults.append(review)

        if THREADS:
            self.reviewSteps = None
            threading.Thread(target=review_moves, args=(moves,),
                             kwargs={'on_progress': keep, 'should_stop': lambda: token != self.reviewToken},
                             daemon=True).start()
        else:
            # Advanced a step per frame: by the Web Worker's engine when the
            # page has one, otherwise by the Python AI
            self.reviewSteps = (iter_review_remote(moves, self._askEngine) if engine_web.ready()
                                else iter_review(moves))

    @staticmethod
    def _askEngine(moves, fen, depth):
        """Start a search in the Web Worker; returns a function that gives
        None until the answer arrives, then (score, best move)."""
        handle = engine_web.request(moves, fen, max_depth=depth)
        if handle is None:
            raise RuntimeError("the engine didn't take the request")

        def answer():
            reply = engine_web.poll(handle)
            if reply is None:
                return None
            if not reply.get('ok'):
                raise RuntimeError(reply.get('error', 'engine error'))
            best = AIMove(reply['start'], reply['end'], reply['promotion']) if reply['start'] else None
            return reply['score'], best
        return answer

    def stepReviewAnalysis(self):
        """Browser only: move the analysis on a step this frame."""
        if self.reviewSteps is None:
            return
        try:
            graded = next(self.reviewSteps)
            if graded is not None:  # None = still waiting for the engine
                self.reviewResults.append(graded)
        except StopIteration:
            self.reviewSteps = None

    def stopReview(self):
        self.reviewSteps = None
        if self.reviewing:
            self.reviewing = False
            self.reviewToken += 1  # tells the analysis thread to stop
            self.reviewPlaying = False

    @property
    def reviewIndex(self) -> int:
        """How many moves of the reviewed game are on the board."""
        return len(self.new.moveLog)

    def reviewStep(self, n: int):
        for _ in range(abs(n)):
            if not (self.new.forward() if n > 0 else self.new.back()):
                break
        self.reviewTimer = 0

    def reviewJump(self, toEnd: bool):
        while (self.new.forward() if toEnd else self.new.back()):
            pass
        self.reviewPlaying = False

    def reviewTogglePlay(self):
        if self.reviewIndex >= len(self.reviewMoves):
            self.reviewJump(False)  # at the end: play again from the start
        self.reviewPlaying = not self.reviewPlaying
        self.reviewTimer = 0

    def updateReviewPlayback(self, dt_ms: int):
        if not self.reviewPlaying:
            return
        self.reviewTimer += dt_ms
        if self.reviewTimer >= 1000:  # one move per second
            self.reviewTimer = 0
            self.new.forward()
        if self.reviewIndex >= len(self.reviewMoves):
            self.reviewPlaying = False  # reached the end

    def _currentReview(self):
        """Grade of the move just played on the board, if analysed yet."""
        i = self.reviewIndex - 1
        return self.reviewResults[i] if 0 <= i < len(self.reviewResults) else None

    def _currentEval(self):
        i = self.reviewIndex
        if i == 0:
            return self.reviewResults[0].evalBefore if self.reviewResults else None
        r = self._currentReview()
        return r.evalAfter if r else None

    def _drawArrow(self, start, end, vs, colour):
        """Arrow between two squares, like chess.com's best-move hint."""
        import math
        sq = self.square
        x1, y1 = self._squarePixel(start, vs)
        x2, y2 = self._squarePixel(end, vs)
        x1, y1, x2, y2 = x1 + sq / 2, y1 + sq / 2, x2 + sq / 2, y2 + sq / 2
        angle = math.atan2(y2 - y1, x2 - x1)
        head, width = sq * 0.38, max(4, sq // 6)
        bx, by = x2 - head * math.cos(angle), y2 - head * math.sin(angle)
        layer = Surface((self.width, self.height), SRCALPHA)
        draw.line(layer, colour, (x1, y1), (bx, by), width)
        side = head * 0.6
        tip = [(x2, y2),
               (bx + side * math.sin(angle), by - side * math.cos(angle)),
               (bx - side * math.sin(angle), by + side * math.cos(angle))]
        draw.polygon(layer, colour, tip)
        self.screen.blit(layer, (0, 0))

    def _drawBadge(self, square, label, vs):
        """Coloured grade badge on the top-right corner of a square."""
        import math
        x, y = self._squarePixel(square, vs)
        r = max(7, self.square * 9 // 40)
        cx, cy = x + self.square - r + 2, y + r - 2
        colour = COLOURS[label]
        draw.circle(self.screen, (255, 255, 255), (cx, cy), r + 2)
        draw.circle(self.screen, colour, (cx, cy), r)
        white = (255, 255, 255)
        if label == "Best":  # a star
            pts = []
            for k in range(10):
                rr = r * (0.72 if k % 2 == 0 else 0.32)
                a = -math.pi / 2 + k * math.pi / 5
                pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
            draw.polygon(self.screen, white, pts)
        elif label == "Good":  # a tick
            w = max(2, r // 3)
            draw.lines(self.screen, white, False,
                       [(cx - r * 0.45, cy), (cx - r * 0.1, cy + r * 0.4), (cx + r * 0.5, cy - r * 0.4)], w)
        else:
            text = {"Excellent": "!", "Inaccuracy": "?!", "Mistake": "?", "Blunder": "??"}[label]
            s = self.badgeFont.render(text, False, white)
            self.screen.blit(s, (cx - s.get_width() // 2, cy - s.get_height() // 2))

    def drawReviewMarks(self):
        vs = self._viewSide(self.side)
        r = self._currentReview()
        if r is None:
            return
        start, end = self.new.moveLog[-1][:2]
        if r.label != "Best" and r.bestMove:
            self._drawArrow(*r.bestMove, vs, (129, 182, 76, 170))
        self._drawBadge(end, r.label, vs)

    def drawReviewSummary(self):
        """Accuracy and grade counts, shown on the starting position."""
        done, total = len(self.reviewResults), len(self.reviewMoves)
        lh = self.small.get_height() + 6
        rows = 2 + (len(LABELS) + 1 if done >= total else 1)
        w, h = min(self.size - self.square // 2, self.square * 6), lh * rows + lh
        x0, y0 = self.ox + (self.size - w) // 2, self.oy + (self.size - h) // 2
        panel = Surface((w, h), SRCALPHA)
        draw.rect(panel, (25, 16, 10, 225), panel.get_rect(), border_radius=self.square // 5)
        self.screen.blit(panel, (x0, y0))
        title = self.medium.render("Game Review", False, (255, 255, 255))
        self.screen.blit(title, (x0 + (w - title.get_width()) // 2, y0 + lh // 2))
        y = y0 + lh // 2 + title.get_height() + lh // 2
        pad = self.square // 3
        colW, colB = x0 + w * 62 // 100, x0 + w * 82 // 100

        def row(name, wText, bText, colour=(235, 220, 200), dot=None):
            if dot:
                draw.circle(self.screen, dot, (x0 + pad, y + self.small.get_height() // 2), 5)
            if name:
                s = self.small.render(name, False, colour)
                self.screen.blit(s, (x0 + pad + (14 if dot else 0), y))
            for text, cx in ((wText, colW), (bText, colB)):
                t = self.small.render(text, False, colour)
                self.screen.blit(t, (cx - t.get_width() // 2, y))

        if done < total:
            s = self.small.render(f"Analysing move {done + 1} of {total}...", False, (235, 220, 200))
            self.screen.blit(s, (x0 + (w - s.get_width()) // 2, y))
            y += lh
            barW = w - pad * 2
            draw.rect(self.screen, (72, 48, 32), (x0 + pad, y, barW, 8), border_radius=4)
            draw.rect(self.screen, (129, 182, 76), (x0 + pad, y, barW * done // max(1, total), 8), border_radius=4)
            return
        row("", "White", "Black", (255, 255, 255))
        y += lh
        acc = [accuracy(self.reviewResults, side) for side in (True, False)]
        row("Accuracy", *[("-" if a is None else str(round(a))) for a in acc], (255, 255, 255))
        y += lh
        for label, (wc, bc) in summary(self.reviewResults).items():
            row(label, str(wc), str(bc), dot=COLOURS[label])
            y += lh

    def reviewBar(self):
        """Move and grade on the left, playback controls and Exit on the right."""
        y = self.oy + self.size
        draw.rect(self.screen, self.barColour, (0, y, self.width, self.bar))
        pad = self.bar // 3
        mx, my = mouse.get_pos()

        # Evaluation strip along the top of the bar: White's share = their winning chance
        ev = self._currentEval()
        stripH = max(3, self.bar // 7)
        draw.rect(self.screen, (40, 40, 40), (0, y, self.width, stripH))
        if ev is not None:
            draw.rect(self.screen, (240, 240, 240), (0, y, int(self.width * win_percent(ev) / 100), stripH))
        midY = y + stripH + (self.bar - stripH) // 2

        # Exit button, right edge
        surf = self.small.render("Exit", False, self.barText)
        w = surf.get_width() + pad
        x = self.width - pad - w
        rect = Rect(x, y + stripH + 3, w, self.bar - stripH - 6)
        hover = rect.collidepoint(mx, my)
        draw.rect(self.screen, (95, 66, 45) if hover else (72, 48, 32), rect, border_radius=4)
        self.screen.blit(surf, (x + pad // 2, midY - surf.get_height() // 2))
        if hover and self.click:
            self.click = False
            self.goToMenu()

        # Playback controls, drawn as shapes (the pixel font has no arrows)
        size = self.bar - stripH - 8
        controls = [('start', lambda: self.reviewJump(False)), ('back', lambda: self.reviewStep(-1)),
                    ('pause' if self.reviewPlaying else 'play', self.reviewTogglePlay),
                    ('forward', lambda: self.reviewStep(1)), ('end', lambda: self.reviewJump(True))]
        x -= pad + len(controls) * (size + 4)
        controlsLeft = x
        for kind, action in controls:
            rect = Rect(x, midY - size // 2, size, size)
            hover = rect.collidepoint(mx, my)
            draw.rect(self.screen, (95, 66, 45) if hover else (72, 48, 32), rect, border_radius=4)
            self._drawControl(kind, rect)
            if hover and self.click:
                self.click = False
                action()
            x += size + 4

        # Left: "12. Nf3  Mistake  0.4", or progress while still analysing
        i = self.reviewIndex
        r = self._currentReview()
        parts = []
        if i == 0:
            parts.append(("Start", self.barText))
        else:
            san = self.new.moveLog[-1][2]
            num = f"{(i + 1) // 2}{'.' if i % 2 else '...'}"
            parts.append((f"{num} {san.replace('+', '').replace('#', '').replace('=', '')}", self.barText))
            if r:
                parts.append((r.label, COLOURS[r.label]))
            else:
                parts.append(("analysing", self.barDim))
        if ev is not None:
            parts.append((eval_text(ev), self.barDim))
        if i == len(self.reviewMoves) and self.reviewResultText not in ('*', ''):
            parts.append((self.reviewResultText, self.barText))
        x = pad
        for text, colour in parts:
            s = self.small.render(text, False, colour)
            if x + s.get_width() > controlsLeft - pad:
                break
            self.screen.blit(s, (x, midY - s.get_height() // 2))
            x += s.get_width() + pad

    def _drawControl(self, kind, rect):
        c = self.barText
        cx, cy, s = rect.centerx, rect.centery, rect.width * 0.28
        tri = lambda x, d: [(x - d * s * 0.7, cy - s), (x - d * s * 0.7, cy + s), (x + d * s * 0.7, cy)]
        if kind == 'play':
            draw.polygon(self.screen, c, tri(cx, 1))
        elif kind == 'pause':
            for dx in (-s * 0.5, s * 0.5):
                draw.rect(self.screen, c, (cx + dx - s * 0.25, cy - s, s * 0.5, s * 2))
        elif kind in ('forward', 'back'):
            draw.polygon(self.screen, c, tri(cx, 1 if kind == 'forward' else -1))
        else:  # jump to start / end: triangle plus a bar
            d = 1 if kind == 'end' else -1
            draw.polygon(self.screen, c, tri(cx - d * s * 0.3, d))
            draw.rect(self.screen, c, (cx + d * s * 0.6 - s * 0.15, cy - s, s * 0.3, s * 2))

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
            surf = self.small.render(label, False, self.barText)
            w = surf.get_width() + pad
            rect = Rect(x - w, y + 4, w, self.bar - 8)
            hover = rect.collidepoint(mx, my) and not disabled
            draw.rect(self.screen, (95, 66, 45) if hover else (72, 48, 32), rect, border_radius=4)
            surf = self.small.render(label, False, self.barDim if disabled else self.barText)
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
            return self.small.render(text, False, colour)
        parts = [self.small.render(t, False, colour) for t in text.split(':')]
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

    def drawToast(self, y=None):
        """Short message near the bottom of the board (or at height y)."""
        if not self.toastText or time.get_ticks() > self.toastUntil:
            return
        surf = self.small.render(self.toastText, False, (255, 255, 255))
        w, h = surf.get_width() + 24, surf.get_height() + 14
        x = self.ox + (self.size - w) // 2
        if y is None:
            y = self.oy + self.size - h - 10
        box = Surface((w, h), SRCALPHA)
        draw.rect(box, (20, 14, 10, 215), (0, 0, w, h), border_radius=8)
        self.screen.blit(box, (x, y))
        self.screen.blit(surf, (x + 12, y + 7))

    def updateCaption(self):
        """Show the latest moves in the window title."""
        if self.browsing:
            text = "Chess  |  Saved Games"
        elif self.m:
            text = "Chess"
        elif self.reviewing:
            text = "Chess  |  Game Review"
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
            elif e.type == VIDEORESIZE and not WEB:  # the browser version sizes itself in fitBrowser()
                self.resize(e.w, e.h)
            elif e.type == MOUSEBUTTONDOWN and e.button == 3:
                self._clearSelection()
            elif self.browsing and e.type == MOUSEWHEEL:
                self.saveScroll = max(0, self.saveScroll - e.y)
            elif self.browsing and e.type == KEYDOWN:
                if e.key in (K_ESCAPE, K_q):
                    self.closeSaves()  # back to wherever it was opened from
                elif e.key == K_UP:
                    self.moveSaveSelection(-1)
                elif e.key == K_DOWN:
                    self.moveSaveSelection(1)
                elif e.key in (K_RETURN, K_KP_ENTER) and self.saves:
                    self.continueSave(self._selectedSave())
                elif e.key == K_DELETE:
                    self.deleteSave()
            elif self.m and e.type == MOUSEWHEEL:
                self.setLevel(self.ai_level + (1 if e.y > 0 else -1))
            elif self.m and e.type == KEYDOWN and e.key in (K_LEFT, K_RIGHT):
                self.setLevel(self.ai_level + (1 if e.key == K_RIGHT else -1))
            elif e.type == KEYDOWN and e.key in (K_q, K_ESCAPE):
                self.goToMenu()
            elif e.type == KEYDOWN and self.reviewing:
                if e.key == K_LEFT:
                    self.reviewStep(-1)
                elif e.key == K_RIGHT:
                    self.reviewStep(1)
                elif e.key in (K_HOME, K_UP):
                    self.reviewJump(False)
                elif e.key in (K_END, K_DOWN):
                    self.reviewJump(True)
                elif e.key == K_SPACE:
                    self.reviewTogglePlay()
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
                elif e.key == K_f and self.ai_depth == 0:
                    self.flip = not self.flip
                    self.toast("Flip board: on" if self.flip else "Flip board: off", 1500)

    def frame(self, dt_ms: int = 16):
        """One frame: handle input, run the game, draw everything."""
        pressed = mouse.get_pressed()[0]
        self.click = pressed and not self.mbhold  # only a new press counts
        self.mbhold = pressed
        self.handleEvents()
        if WEB:
            self.fitBrowser()
        # Time the AI spent thinking inside the last frame is already on its clock
        dt_ms, self.searchMs = max(0, dt_ms - self.searchMs), 0
        side = self.side
        if self.browsing:
            self.drawSaves()
            # just above the buttons, clear of the list
            self.drawToast(self.saveButtonsTop - self.small.get_height() - 26)
        elif self.m:
            self.menu(dt_ms)
            self.drawToast()
        elif self.reviewing:
            self.stepReviewAnalysis()
            self.updateReviewPlayback(dt_ms)
            self.draw_board(side)
            self.drawReviewMarks()
            if self.reviewIndex == 0:
                self.drawReviewSummary()
            self.reviewBar()
            self.drawToast()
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


async def main_async():
    """The game loop. It's async so the web version can hand control back to
    the browser every frame (await asyncio.sleep(0)); on the desktop that
    costs nothing."""
    g1 = play(True, flip=False, ai_depth=0)  # the menu sets side and AI level
    clock = time.Clock()
    while g1.running:
        dt = clock.tick(60)  # cap at 60 FPS so the loop doesn't max out a CPU core
        g1.frame(dt)
        await asyncio.sleep(0)
    if not WEB:
        pygame.quit()


def selftest() -> int:
    """`Chess --selftest`: check, without opening a window, that this build
    finds its files and its C++ engine. Used by the build workflow on the
    finished apps. Returns the exit code; details go to selftest.txt."""
    import game
    lines, ok = [], True

    def check(name, passed, detail=''):
        nonlocal ok
        ok = ok and bool(passed)
        lines.append(f"{'ok  ' if passed else 'FAIL'} {name} {detail}".rstrip())

    check("sprite sheet", os.path.isfile(os.path.join(HERE, 'style', 'pixle', 'spritesheet.png')))
    check("font", os.path.isfile(os.path.join(HERE, 'Fonts', 'ka1.ttf')))
    native = game.engine_native
    check("C++ engine loaded", game.backend() == 'native',
          '' if game.backend() == 'native' else f"({native.load_error() if native else 'no ctypes'})")
    if game.backend() == 'native':
        check("engine library is inside the app", not getattr(sys, 'frozen', False)
              or native.library_path().startswith(getattr(sys, '_MEIPASS', '?')), native.library_path())
        check("perft(3) = 8902", native.Game().perft(3) == 8902)
        board = Board()
        board.move('e2', 'e4')
        move = best_move(board, 2)
        check("AI answers 1. e4", move is not None and board.move(move[0], move[1]), board.moveText())
    text = '\n'.join(lines + ["SELFTEST " + ("PASSED" if ok else "FAILED")])
    if sys.stdout:  # a windowed app on Windows has no console to print to
        print(text)
    try:
        with open(os.path.join(SAVE_DIR if os.access(SAVE_DIR, os.W_OK) else os.getcwd(), 'selftest.txt'), 'w') as f:
            f.write(text + '\n')
    except OSError:
        pass
    return 0 if ok else 1


def main():
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
