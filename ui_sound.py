"""Sound effects: a knock for a move, and different ones for a capture,
castling, check, promotion and the end of the game.

The files in sounds/ are made by make_sounds.py. If the computer has no
sound device (or the files are missing), the game simply stays silent.
"""
import os

import pygame

from ui_common import HERE

NAMES = ('move', 'capture', 'castle', 'check', 'promote', 'end')


def for_move(notation: str) -> str:
    """Which sound fits a move, from its notation ('Nxe5+', 'O-O', 'e8=Q')."""
    if '+' in notation or '#' in notation:
        return 'check'
    if '=' in notation:
        return 'promote'
    if notation.startswith('O-O'):
        return 'castle'
    if 'x' in notation:
        return 'capture'
    return 'move'


class Sounds:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.played = []      # names asked for, newest last (the tests look at this)
        self._loaded = None   # name -> Sound, once loading has been tried

    def _load(self) -> dict:
        if self._loaded is None:
            self._loaded = {}
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init()
                for name in NAMES:
                    self._loaded[name] = pygame.mixer.Sound(os.path.join(HERE, 'sounds', name + '.ogg'))
            except (pygame.error, OSError, NotImplementedError):
                self._loaded = {}   # no sound device, or no files: stay silent
        return self._loaded

    def play(self, name: str):
        if not self.enabled:
            return
        self.played.append(name)
        del self.played[:-20]
        sound = self._load().get(name)
        if sound is not None:
            try:
                sound.play()
            except pygame.error:
                pass
