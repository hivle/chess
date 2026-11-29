#!/usr/bin/env python3
import os
import threading
from game import Board
from ai import best_move
from pygame import *

# Find images/fonts next to this file, so the game starts from any folder
HERE = os.path.dirname(os.path.abspath(__file__))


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


class play:
    white, black, green, red = (230,196,146),(84,54,36),(0,153,76),(255,0,0)

    def __init__(self, side: bool = True, size: int = 600, flip: bool = False, ai_depth: int = 0):
        init()
        self.new = Board()
        self.flip = flip
        self.m = True
        self.side = side
        self.ai_depth = ai_depth  # 0 = no AI, 1-4 = AI difficulty
        self.size = (size // 8) * 8
        self.square = size // 8
        self.pieceSize = size // 10
        self.cent = (self.square - self.pieceSize) // 2
        raw_images = load_images(os.path.join(HERE, 'style', 'pixle'))
        for key in raw_images:
            raw_images[key] = transform.scale(raw_images[key], (self.pieceSize, self.pieceSize))
        # Map board characters to their images
        self.pieceImages = {
            'P': raw_images['pawn'],   'p': raw_images['pawn1'],
            'R': raw_images['rook'],   'r': raw_images['rook1'],
            'B': raw_images['bishop'], 'b': raw_images['bishop1'],
            'Q': raw_images['queen'],  'q': raw_images['queen1'],
            'N': raw_images['knight'], 'n': raw_images['knight1'],
            'K': raw_images['king'],   'k': raw_images['king1'],
        }
        self.text = font.Font(os.path.join(HERE, 'Fonts', 'ka1.ttf'), self.square // 2)
        self.screen = display.set_mode((size, size))
        self.gameOverText = None

        # Selection state
        self.isSelected = False
        self.selected = (-1, -1)  # pixel coords of selected square
        self.selectedSquare = ''  # chess notation of selected piece
        self.tempresult = []
        self.tempattack = []
        self.mbhold = False
        self.promoPending = None  # (start, end) while the promotion picker is open

        # Translucent overlays: last-move highlight, and dimming behind the picker
        self.lastMoveTint = Surface((self.square, self.square), SRCALPHA)
        self.lastMoveTint.fill((255, 215, 0, 90))
        self.dim = Surface((self.size, self.size), SRCALPHA)
        self.dim.fill((0, 0, 0, 120))

        # Background AI: each search is tagged with a token; undo/redo/new game
        # bump the token so a search started on an old position is ignored
        self.aiToken = 0
        self.aiStartedToken = None
        self.aiResults = {}
        self.caption = None

    def aiThinking(self) -> bool:
        return self.aiStartedToken == self.aiToken and self.aiToken not in self.aiResults

    def _aiWorker(self, board, token):
        self.aiResults[token] = best_move(board, self.ai_depth)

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
            # Search a copy, so the real board can be drawn/undone meanwhile
            threading.Thread(target=self._aiWorker, args=(self.new.copy(), self.aiToken),
                             daemon=True).start()

    def cancelAI(self):
        self.aiToken += 1

    def _isAITurn(self, side: bool) -> bool:
        return self.ai_depth > 0 and self.whiteTurn != side

    def undo(self, side: bool) -> bool:
        """Undo one move, or in AI mode back to the player's turn."""
        if not self.new.back():
            return False
        if self._isAITurn(side):
            self.new.back()
        self.cancelAI()
        return True

    def redo(self, side: bool) -> bool:
        """Redo one move, or in AI mode the player's move plus the AI's reply."""
        if not self.new.forward():
            return False
        if self._isAITurn(side):
            self.new.forward()
        self.cancelAI()
        return True

    def updateCaption(self):
        """Show the latest moves (and AI status) in the window title."""
        if self.m:
            text = "Chess"
        else:
            moves = self.new.moveText().split(' ')
            recent = ' '.join(moves[-9:])  # last few moves fit in the title bar
            text = f"Chess  |  {recent}" if recent else "Chess"
            if self.aiThinking():
                text += "   (AI thinking...)"
        if text != self.caption:
            display.set_caption(text)
            self.caption = text

    @property
    def whiteTurn(self):
        """Single source of truth for whose turn it is."""
        return self.new.state["whiteTurn"]

    def gameOver(self, whiteWin: bool, isDraw: bool = False):
        if isDraw:
            self.gameOverText = "Draw!"
        elif whiteWin:
            self.gameOverText = "White Wins!"
        else:
            self.gameOverText = "Black Wins!"

    def drawGameOver(self):
        if self.gameOverText is None:
            return
        overlay = Surface((self.size, self.size), SRCALPHA)
        overlay.fill((0, 0, 0, 140))
        self.screen.blit(overlay, (0, 0))
        text_surface = self.text.render(self.gameOverText, True, (255, 255, 255))
        tx = (self.size - text_surface.get_width()) // 2
        ty = (self.size - text_surface.get_height()) // 2
        self.screen.blit(text_surface, (tx, ty))

    def _viewSide(self, side: bool) -> bool:
        """Return the effective view side accounting for flip mode."""
        if self.flip:
            return self.whiteTurn if side else not self.whiteTurn
        return side

    def markCheck(self, side: bool = True):
        vs = self._viewSide(side)
        for isWhite in (True, False):
            if self.new.inCheck(isWhite):
                x, y = self.new.listPos(self.new.locateKing(isWhite))
                if not vs:
                    x, y = 7 - x, 7 - y
                draw.rect(self.screen, self.red, (y * self.square, x * self.square, self.square, self.square), self.square // 16)

    def _menu_button(self, label, y, mx, my, clicked,
                     colour=(255, 255, 255), hoverColour=(230, 230, 230)):
        """Draw a centered menu button, return True if clicked."""
        normal = self.text.render(label, True, colour)
        hover = self.text.render(label, True, hoverColour)
        x = (self.size - normal.get_width()) // 2
        rect = Rect(x, y, normal.get_width() + 10, normal.get_height())
        is_hover = rect.collidepoint(mx, my)
        self.screen.blit(hover if is_hover else normal, (x, y))
        return is_hover and clicked

    def menu(self):
        draw.rect(self.screen, self.white, (0, 0, self.size, self.size))
        title = self.text.render("Chess", True, (84, 54, 36))
        self.screen.blit(title, ((self.size - title.get_width()) // 2, self.size // 4))

        mx, my = mouse.get_pos()
        clicked = mouse.get_pressed()[0] and not self.mbhold

        y0 = self.size // 2 - self.square
        gap = self.square * 3 // 4

        options = [
            ("Play as White" if self.side else "Play as Black", 'side'),  # click to switch
            ("2 Player", 0),
            ("AI Easy", 1),
            ("AI Medium", 2),
            ("AI Hard", 3),
            ("Quit", -1),
        ]
        for i, (label, depth) in enumerate(options):
            # The colour setting is drawn in brown so it reads as a switch, not a mode
            colours = ((84, 54, 36), (140, 95, 60)) if depth == 'side' else ()
            if self._menu_button(label, y0 + i * gap, mx, my, clicked, *colours):
                if depth == 'side':
                    self.side = not self.side  # which colour you play (and see at the bottom)
                elif depth == -1:
                    # Let the main loop shut down cleanly (pygame.quit() alone
                    # doesn't exit and crashes the next draw call)
                    event.post(event.Event(QUIT))
                else:
                    self.ai_depth = depth
                    self.m = False
                    self.mbhold = True

        self.mbhold = mouse.get_pressed()[0]

    def _clearSelection(self):
        self.promoPending = None
        self.isSelected = False
        self.selected = (-1, -1)
        self.selectedSquare = ''
        self.tempresult = []
        self.tempattack = []

    def _isCurrentPlayerPiece(self, square: str) -> bool:
        clr = self.new.colour(square)
        return (self.whiteTurn and clr == 1) or (not self.whiteTurn and clr == 2)

    def _squarePixel(self, sq, vs):
        """Convert chess square to pixel (x, y) for drawing."""
        r, c = self.new.listPos(sq)
        if vs:
            return c * self.square, r * self.square
        return self.size - c * self.square - self.square, self.size - r * self.square - self.square

    def _clickedSquare(self, vs):
        """Get the chess square under the mouse cursor."""
        mx, my = mouse.get_pos()
        pc, pr = mx // self.square, my // self.square
        if not vs:
            pc, pr = 7 - pc, 7 - pr
        return self.new.chessPos(pr, pc), (mx // self.square * self.square, my // self.square * self.square)

    PROMO_CHOICES = ['Q', 'N', 'R', 'B']

    def _promoCells(self, vs):
        """Screen cells of the promotion picker: a column of 4 squares starting
        at the promotion square and running toward the middle of the board."""
        start, end = self.promoPending
        px, py = self._squarePixel(end, vs)
        col, row = px // self.square, py // self.square
        step = 1 if row < 4 else -1
        white = self.new.colour(start) == 1
        return [(col, row + i * step, p if white else p.lower())
                for i, p in enumerate(self.PROMO_CHOICES)]

    def _promotionPicker(self, vs, newClick):
        """Draw the picker; on a click, promote to the chosen piece or cancel."""
        cells = self._promoCells(vs)
        self.screen.blit(self.dim, (0, 0))
        mx, my = mouse.get_pos()
        for col, row, piece in cells:
            x, y = col * self.square, row * self.square
            hover = (mx // self.square, my // self.square) == (col, row)
            draw.rect(self.screen, (255, 255, 255) if hover else (225, 225, 225),
                      (x, y, self.square, self.square), border_radius=self.square // 6)
            self.screen.blit(self.pieceImages[piece], (x + self.cent, y + self.cent))
        if newClick:
            start, end = self.promoPending
            for col, row, piece in cells:
                if (mx // self.square, my // self.square) == (col, row):
                    self.new.move(start, end, promotion=piece.upper())
                    break
            self._clearSelection()  # chose a piece, or clicked away to cancel

    def select(self, side: bool = True):
        vs = self._viewSide(side)
        mb = mouse.get_pressed()

        if self.promoPending:
            self._promotionPicker(vs, mb[0] and not self.mbhold)
            self.mbhold = mb[0]
            return

        if self.isSelected and not self._isCurrentPlayerPiece(self.selectedSquare):
            self._clearSelection()

        if mb[0] and not self.mbhold:
            sq, pixel = self._clickedSquare(vs)

            # Try to move selected piece to clicked square
            if self.isSelected and sq in self.tempresult + self.tempattack:
                if self.new.isPromotion(self.selectedSquare, sq):
                    # Pawn reached the last rank: let the player pick the piece
                    start = self.selectedSquare
                    self._clearSelection()
                    self.promoPending = (start, sq)
                    self.mbhold = True
                    return
                if self.new.move(self.selectedSquare, sq):
                    self._clearSelection()
                    self.mbhold = True
                    return

            # Select a new piece or clear
            if self._isCurrentPlayerPiece(sq):
                self.tempresult, self.tempattack = self.new.legalFiltered(sq)
                self.isSelected = True
                self.selectedSquare = sq
                self.selected = pixel
            else:
                self._clearSelection()

        # Draw highlights
        if self.isSelected:
            draw.rect(self.screen, self.green, (*self.selected, self.square, self.square), self.square // 16)
            for sq in self.tempresult:
                px, py = self._squarePixel(sq, vs)
                draw.circle(self.screen, self.green, (px + self.square // 2, py + self.square // 2), self.square // 7)
            for sq in self.tempattack:
                px, py = self._squarePixel(sq, vs)
                draw.rect(self.screen, self.red, (px, py, self.square, self.square), self.square // 16)

        self.mbhold = mb[0]

    def draw_base(self):
        for i in range(8):
            for j in range(8):
                if (i + j) % 2:
                    draw.rect(self.screen, self.black, (i * self.square, j * self.square, self.square, self.square))
                else:
                    draw.rect(self.screen, self.white, (i * self.square, j * self.square, self.square, self.square))

    def draw_board(self, side: bool = True):
        self.draw_base()
        vs = self._viewSide(side)
        if self.new.moveLog:  # tint the from/to squares of the last move
            start, end = self.new.moveLog[-1][:2]
            for sq in (start, end):
                self.screen.blit(self.lastMoveTint, self._squarePixel(sq, vs))
        for i, row in enumerate(self.new.board):
            for j, piece in enumerate(row):
                if piece in self.pieceImages:
                    r, c = (i, j) if vs else (7 - i, 7 - j)
                    self.screen.blit(self.pieceImages[piece], (c * self.square + self.cent, r * self.square + self.cent))


def main():
    side = True
    g1 = play(side, flip=False, ai_depth=0)  # menu sets ai_depth
    run = True
    gameEnded = False
    checkedAt = None  # (board, move count) at the last game-over check
    clock = time.Clock()
    while run:
        clock.tick(60)  # cap at 60 FPS so the loop doesn't max out a CPU core
        side = g1.side  # the colour picked in the menu
        for e in event.get():
            if e.type == QUIT:
                run = False
            elif e.type == KEYDOWN and e.key in (K_LEFT, K_RIGHT) and not g1.m:
                changed = g1.undo(side) if e.key == K_LEFT else g1.redo(side)
                if changed:
                    g1._clearSelection()
                    g1.mbhold = True  # consume any held click
                    # Undoing after checkmate/draw resumes the game
                    gameEnded = False
                    g1.gameOverText = None
            elif e.type == KEYDOWN and e.key == K_q:
                g1.m = True
                gameEnded = False
                g1.gameOverText = None
                g1.new = Board()  # new Board() resets whiteTurn to True
                g1.cancelAI()
                g1._clearSelection()
                g1.mbhold = True  # consume any held click
            elif e.type == MOUSEBUTTONDOWN:
                if e.button == 3:
                    g1._clearSelection()

        if g1.m:
            g1.menu()
        else:
            g1.draw_board(side)
            g1.markCheck(side)
            if not gameEnded:
                # AI move: the AI plays whichever colour you didn't pick
                if g1._isAITurn(side):
                    g1.updateAI(side)  # non-blocking: thinks in a background thread
                else:
                    g1.select(side)

            # Check game-over conditions - only when the position changed, since
            # mate detection is expensive and would steal CPU from the AI thread
            if not gameEnded and (id(g1.new), len(g1.new.moveLog)) != checkedAt:
                checkedAt = (id(g1.new), len(g1.new.moveLog))
                if g1.new.isDraw(g1.whiteTurn):
                    g1.gameOver(False, isDraw=True)
                    gameEnded = True
                elif g1.new.isMate(g1.whiteTurn):
                    g1.gameOver(whiteWin=not g1.whiteTurn)
                    gameEnded = True

            if gameEnded:
                g1.drawGameOver()

        g1.updateCaption()
        display.flip()
    quit()


if __name__ == "__main__":
    main()
