"""The title screen: a demo game in the background, the game modes, the
settings switches and the AI level dial. Mixed into play.play."""
import math

from pygame import draw, mouse, transform, Rect, Surface
from pygame.locals import SRCALPHA

import ai
from game import Board
from ui_common import CLOCK_CHOICES, clock_label


class MenuMixin:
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
            move = None if over else ai.best_move(self.demo, 1)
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
                   ("Saved Games", 'saves'), ("Quit", -1)]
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
        # (what it says now, what a click does, everything it can say)
        settings = [("Play as White" if self.side else "Play as Black", 'side', ("Play as White", "Play as Black")),
                    (clock_label(CLOCK_CHOICES[self.clockSetting]), 'clock', [clock_label(c) for c in CLOCK_CHOICES]),
                    ("Flip board: on" if self.flip else "Flip board: off", 'flip', ("Flip board: on", "Flip board: off")),
                    ("Sound: on" if self.sounds.enabled else "Sound: off", 'sound', ("Sound: on", "Sound: off"))]
        y = self.height - margin
        mainButtons = list(self.menuButtons.values())
        for label, action, wordings in reversed(settings):
            text = self._renderText(label, (245, 235, 220))
            pad = text.get_height() // 2
            rect = Rect(margin, y - text.get_height() - pad * 2, text.get_width() + pad * 2,
                        text.get_height() + pad)
            # A wide game-mode button (e.g. "Saved Games") can reach this far left:
            # move the switch up until it's clear of it. Room is kept for the
            # switch's widest wording, so clicking it never makes the others jump.
            widest = max(self._renderText(w, (245, 235, 220)).get_width() for w in wordings)
            room = Rect(rect.x, rect.y, widest + pad * 2, rect.height)
            while room.y > 0 and room.inflate(pad * 2, 0).collidelist(mainButtons) != -1:
                room.y -= 4
            rect.y = room.y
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
                elif action == 'sound':
                    self.sounds.enabled = not self.sounds.enabled
                    self.sounds.play('move')   # so you hear what you switched on
                else:
                    self.clockSetting = (self.clockSetting + 1) % len(CLOCK_CHOICES)
            y = rect.y - pad // 2
        self._levelDial(margin, y, mx, my)

    def _levelDial(self, left: int, bottom: int, mx: int, my: int):
        """The AI difficulty dial: a knob with a mark per level, 1 (bottom left) round
        to the strongest (bottom right). Click or drag around it to turn it; the mouse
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
        # The level, and the rating it plays at
        self._shadowText(self.small, f"AI level {self.ai_level}", (225, 205, 175), (tx, cy - self.medium.get_height()))
        self._shadowText(self.medium, f"{ai.level_elo(self.ai_level)} Elo", pale, (tx, cy))
