#!/usr/bin/env python3
"""Chess with a pygame window: menu, AI opponent, clock, save/load."""
import asyncio
import os
import random
import sys
import threading
from game import Board
import ai
import engine_web
import livestate
from ai import best_move, accepts_draw, AIMove
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')  # no "Hello from pygame" line
# Import pygame's parts by name: "from pygame import *" leaves some of them
# out in the browser build (pygbag), where the game then crashed on init()
import pygame
from pygame import display, draw, event, image, mouse, time, transform, Rect, Surface
from ui_common import HERE, WEB, THREADS, SAVE_DIR, CLOCK_CHOICES, PixelFont, load_images, formatTime
from ui_menu import MenuMixin
from ui_saves import SavesMixin
from ui_review import ReviewMixin
import ui_sound
from pygame.locals import (
    QUIT, KEYDOWN, MOUSEBUTTONDOWN, MOUSEWHEEL, VIDEORESIZE, RESIZABLE, SRCALPHA,
    K_LEFT, K_RIGHT, K_UP, K_DOWN, K_HOME, K_END, K_SPACE, K_RETURN, K_KP_ENTER,
    K_ESCAPE, K_DELETE, K_q, K_r, K_d, K_s, K_l, K_f, K_m,
)

class play(MenuMixin, SavesMixin, ReviewMixin):
    """The game window. The title screen, Saved Games and Game Review live in
    ui_menu.py, ui_saves.py and ui_review.py; this class has the board, the
    computer opponent, the clock, the status bar and the main loop."""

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
        self.sounds = ui_sound.Sounds()   # M or the menu switch turns them off
        self.soundAt = None               # (board, moves played) the last time a sound was considered
        self.opening, self.openingAt = '', None   # the opening's name, and the position it was looked up for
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

    # Settings the other screens read through the game object. They resolve
    # this module's names each time, so the browser build - and tests - change
    # them in one place.
    @property
    def isWeb(self) -> bool:
        return WEB

    @property
    def useThreads(self) -> bool:
        return THREADS

    @property
    def saveDir(self) -> str:
        return SAVE_DIR

    @property
    def engineWeb(self):
        return engine_web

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
        return ai.LEVELS[self.ai_level]['tier'] if self.aiOn else 0

    @ai_depth.setter
    def ai_depth(self, depth: int):
        self.aiOn = depth > 0
        if depth > 0 and ai.LEVELS[self.ai_level]['tier'] != depth:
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
        """The game so far as (start, end, promotion), for the engine."""
        return [(s, e, promo) for s, e, _, promo in self.new.moveLog]

    def _aiWorker(self, board, moves, token):
        self.aiResults[token] = best_move(board, level=self.ai_level, moves=moves)

    def updateAI(self, side: bool):
        """Start the AI on its turn, and play its move once the search is done.
        On the desktop the search runs in a thread so the window keeps
        responding. In the browser there are no threads: the engine runs in
        a Web Worker and is asked each frame whether it has answered. If the
        worker can't be used, the page's own engine searches on the next
        frame (after the player's move and "AI thinking..." are on screen)."""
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
            # pass the game's moves so the AI knows about repetitions
            if THREADS:
                threading.Thread(target=self._aiWorker,
                                 args=(self.new.copy(), self._moveList(), self.aiToken),
                                 daemon=True).start()
            elif engine_web.ready():
                handle = engine_web.request(self._moveList(), self.new.toFEN(),
                                            seed=random.getrandbits(32), **ai.level_limits(self.ai_level))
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
                # not ok: aiRemote is cleared, so the page's own engine searches next frame
        elif not THREADS:
            # The whole search happens inside this frame. Charge it to the AI's
            # clock now, while it's still the AI's turn; otherwise the next
            # frame's long dt would come off the player's clock instead.
            started = time.get_ticks()
            self._aiWorker(self.new.copy(), self._moveList(), self.aiToken)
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
        self.sounds.play('end')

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

    def openingName(self) -> str:
        """The opening the game on the board has followed ('' if none),
        looked up once per position."""
        at = (id(self.new), len(self.new.moveLog))
        if self.openingAt != at:
            self.openingAt = at
            self.opening = ai.opening_name(self.new) if at[1] else ''
        return self.opening

    def updateCaption(self):
        """Show the opening's name and the latest moves in the window title."""
        if self.browsing:
            text = "Chess  |  Saved Games"
        elif self.m:
            text = "Chess"
        elif self.reviewing:
            opening = self.openingName()
            text = "Chess  |  Game Review" + (f"  |  {opening}" if opening else "")
        else:
            moves = self.new.moveText().split(' ')
            recent = ' '.join(moves[-9:])  # last few moves fit in the title bar
            opening = self.openingName()
            text = "Chess" + (f"  |  {opening}" if opening else "") + (f"  |  {recent}" if recent else "")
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
            elif e.type == KEYDOWN and e.key == K_m:
                self.sounds.enabled = not self.sounds.enabled
                self.toast("Sound: on" if self.sounds.enabled else "Sound: off", 1500)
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

    def moveSound(self):
        """Play the sound of the latest move when a move has just been played
        (or stepped to in Game Review). Taking moves back, and a board that
        was just set up or loaded, are silent."""
        at = (id(self.new), len(self.new.moveLog))
        before, self.soundAt = self.soundAt, at
        if before is not None and before[0] == at[0] and at[1] > before[1]:
            self.sounds.play(ui_sound.for_move(self.new.moveLog[-1][2]))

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
            self.moveSound()
        else:
            self.tickClock(dt_ms)
            self.draw_board(side)
            if not self.gameEnded:
                if self._isAITurn(side):
                    self.updateAI(side)  # non-blocking: thinks in a background thread
                else:
                    self.select(side)
            self.moveSound()   # before the game-over check, so mate sounds like: move, then the end
            self.checkGameOver()
            if self.gameEnded:
                self.drawGameOver()
            self.statusBar()
            self.drawToast()
        self.updateCaption()
        display.flip()
        livestate.autosave(self)  # browser only: for carrying on in a new tab


async def main_async():
    """The game loop. It's async so the web version can hand control back to
    the browser every frame (await asyncio.sleep(0)); on the desktop that
    costs nothing."""
    if WEB:
        # The engine in the page (WebAssembly) may still be loading
        for _ in range(1500):
            if engine_web.rules_status() != 'loading':
                break
            await asyncio.sleep(0.02)
        if not engine_web.available():
            await _engineMissing(f"The chess engine did not load ({engine_web.rules_status()}).",
                                 "Reload the page to try again.")
            return
    g1 = play(True, flip=False, ai_depth=0)  # the menu sets side and AI level
    livestate.resume(g1)  # browser only: carry on from another tab, if the site asked for that
    clock = time.Clock()
    while g1.running:
        dt = clock.tick(60)  # cap at 60 FPS so the loop doesn't max out a CPU core
        g1.frame(dt)
        await asyncio.sleep(0)
    if not WEB:
        pygame.quit()


async def _engineMissing(*lines):
    """The web page has no engine, so there is no game: say so and stop."""
    pygame.init()
    screen = display.set_mode((600, 637))
    small = PixelFont(os.path.join(HERE, 'Fonts', 'ka1.ttf'), 14)
    while True:
        screen.fill(play.barColour)
        for i, line in enumerate(lines):
            text = small.render(line, False, play.barText)
            screen.blit(text, ((600 - text.get_width()) // 2, 280 + i * 34))
        display.flip()
        for e in event.get():
            if e.type == QUIT:
                return
        await asyncio.sleep(0.1)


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
    check("sounds", all(os.path.isfile(os.path.join(HERE, 'sounds', n + '.ogg')) for n in ui_sound.NAMES))
    engine = game.engine
    check("C++ engine loaded", engine.available(), '' if engine.available() else f"({engine.load_error()})")
    if engine.available():
        check("engine library is inside the app", not getattr(sys, 'frozen', False)
              or engine.library_path().startswith(getattr(sys, '_MEIPASS', '?')), engine.library_path())
        check("perft(3) = 8902", engine.Game().perft(3) == 8902)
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
    import game
    if not game.engine.available():
        sys.exit(game.engine.load_error())
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
