"""The Game Review screen: stepping through a finished game with every move
graded. Mixed into play.play. The grading itself is in review.py."""
import math
import os
import threading

from pygame import draw, mouse, Rect, Surface
from pygame.locals import SRCALPHA

import savegames as sg
from game import Board
from review import (review_moves, accuracy, summary, eval_text,
                    win_percent, COLOURS, LABELS)


class ReviewMixin:
    def reviewCurrent(self):
        """Review the game that just ended."""
        moves = [(s, e, p) for s, e, _, p in self.new.moveLog]
        self.startReview(moves, self.forcedResult or self.new.result(),
                         savedAs=self.saveFile, details=self.saveDetails())

    def startReview(self, moves, result='*', savedAs=None, details=None, fromSaves=False):
        """Show a game move by move, grading every move in the background.
        savedAs: the saved game it is in, if any; details: who played and how,
        for saving it (see saveDetails); fromSaves: opened from Saved Games."""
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
        self.reviewSaveFile, self.reviewSaveDetails, self.reviewFromSaves = savedAs, details, fromSaves
        self.reviewPlaying = False
        self.reviewTimer = 0
        self.reviewToken += 1
        token = self.reviewToken

        def keep(done, total, review):
            if token == self.reviewToken:  # ignore a review that was abandoned
                self.reviewResults.append(review)

        threading.Thread(target=review_moves, args=(moves,),
                         kwargs={'on_progress': keep, 'should_stop': lambda: token != self.reviewToken},
                         daemon=True).start()

    def saveReview(self):
        """Save the game under review - the whole game, wherever it is stepped
        to. A game opened from Saved Games is already there; a game reviewed
        after it ended is saved (or its earlier save brought up to date)."""
        if self.reviewFromSaves and self.reviewSaveFile and os.path.isfile(self.reviewSaveFile):
            self.toast("This game is already in Saved Games")
            return
        board = Board()
        for s, e, p in self.reviewMoves:
            board.move(s, e, False, p)
        details = dict(self.reviewSaveDetails or {'white': "White", 'black': "Black"})
        if self.reviewResultText in ('1-0', '0-1', '1/2-1/2') and board.result() == '*':
            details['result'] = self.reviewResultText  # resigned, out of time or agreed
        try:
            self.reviewSaveFile = sg.save_game(self.saveDir, board, self.reviewSaveFile, **details)
            self.saveFile = self.reviewSaveFile
            self.toast("Game saved")
        except OSError as e:
            self.toast(f"Couldn't save: {e.strerror}")

    def stopReview(self):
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
        """Move and grade on the left; Save, playback controls and Exit on the right."""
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
        # Save, left of the controls
        surf = self.small.render("Save", False, self.barText)
        w = surf.get_width() + pad
        rect = Rect(x - pad // 2 - w, y + stripH + 3, w, self.bar - stripH - 6)
        self.reviewButtons = {'Save': rect}
        hover = rect.collidepoint(mx, my)
        draw.rect(self.screen, (95, 66, 45) if hover else (72, 48, 32), rect, border_radius=4)
        self.screen.blit(surf, (rect.x + pad // 2, midY - surf.get_height() // 2))
        if hover and self.click:
            self.click = False
            self.saveReview()
        controlsLeft = rect.x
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
