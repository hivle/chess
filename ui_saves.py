"""Saving and loading games, and the Saved Games screen. Mixed into play.play."""
from pygame import draw, mouse, time, Rect

import savegames as sg
from ui_common import CLOCK_CHOICES


class SavesMixin:
    def _playerNames(self):
        if self.ai_depth == 0:
            return "White", "Black"
        computer = f"Computer (level {self.ai_level})"
        return ("Player", computer) if self.side else (computer, "Player")

    def saveDetails(self) -> dict:
        """What a save records besides the moves: the result if the game ended
        without mate, the players, the AI's level, the clocks."""
        white, black = self._playerNames()
        clocks = (self.timeLeft[True], self.timeLeft[False])
        limit = CLOCK_CHOICES[self.clockSetting] if clocks[0] is not None else None   # (seconds, increment)
        return dict(result=self.forcedResult, white=white, black=black, mode=self.ai_depth,
                    playerWhite=self.side, timeControl=limit, clocks=clocks, level=self.ai_level)

    def save(self):
        """Save this game. The first save makes a new file in the saved-games
        list; saving again later updates that same file."""
        try:
            self.saveFile = sg.save_game(self.saveDir, self.new, self.saveFile, **self.saveDetails())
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
        self.resumeGame(loaded, info)
        self.saveFile = info.path
        # A game that was resigned / lost on time ends without mate on the board
        result = loaded.loadedResult
        if result in ('1-0', '0-1', '1/2-1/2') and loaded.result() == '*':
            headline = {"1-0": "White wins", "0-1": "Black wins", "1/2-1/2": "Draw"}[result]
            self.endGame(headline, "result of the saved game", result)
        self.toast("Game loaded")

    def resumeGame(self, loaded, info):
        """Put a loaded game on the board, with its AI level, side and clocks."""
        self.ai_depth, self.side = info.mode, info.playerWhite
        if info.level:
            self.setLevel(info.level)
        if info.timeControl in CLOCK_CHOICES:
            self.clockSetting = CLOCK_CHOICES.index(info.timeControl)
        self.newGame()
        self.new = loaded
        clocks = info.clocks
        self.timeLeft = {True: clocks[0], False: clocks[1]} if clocks else {True: None, False: None}
        self.lastMoves = len(loaded.moveLog)
        self.clockAt = {self.lastMoves: dict(self.timeLeft)}
        self.browsing, self.m = False, False

    # ── Saved games screen ────────────────────────────────────────────────

    def openSaves(self):
        self.browsing = True
        self.refreshSaves()
        self.saveSel, self.saveScroll = 0, 0

    def refreshSaves(self):
        try:
            self.saves = sg.list_saves(self.saveDir)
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
        self.startReview([(s, e, p) for s, e, _, p in loaded.moveLog], result, savedAs=info.path, fromSaves=True)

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
