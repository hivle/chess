"""Carrying the game over to a new browser tab (web version only).

The site the game is shown on has a button that opens it in a new tab. The
new tab starts the game from nothing, so:

- while it runs, the game keeps its whole current state in the browser's
  localStorage under 'chess-live' (autosave, called every frame, writes only
  when something changed);
- the site's button writes the time (Date.now()) to 'resume:' + the page's
  path. A game that starts and finds that stamp less than a minute old removes
  it and carries on from 'chess-live' (resume) instead of showing the menu.

The state is JSON:

    {"v": 1,
     "screen": "menu", "game" or "review",
     "saves": true while the Saved Games list is open on top of that screen,
     "side", "level", "clock", "flip", "sound": the menu's settings,
     "game":   {"pgn": the game as a save's PGN text (savegames.py: the moves,
                       AI or two players, level, side, clocks),
                "redo": undone moves, "clockAt": the clocks after earlier moves
                       (for undo; empty without a clock),
                "over": [headline, detail, result] once the game has ended,
                "saveFile": the saved game this one is kept in},
     "review": {"moves": the game under review, "at": moves shown, "result"}}

Outside a browser there is no storage: autosave and resume do nothing.
"""
import json
import os
import sys

import savegames as sg
from game import Board
from ui_common import CLOCK_CHOICES

KEY = 'chess-live'
RESUME_PREFIX = 'resume:'
RESUME_MS = 60_000   # how long the site's "carry on in a new tab" stamp counts


def _window():
    """The browser's window object, or None outside a browser."""
    if sys.platform != 'emscripten':
        return None
    try:
        import platform as browser  # pygbag's bridge to JavaScript
        return browser.window
    except Exception:
        return None


def _settings(g) -> tuple:
    return g.side, g.ai_level, g.clockSetting, g.flip, g.sounds.enabled


def _changes(g) -> tuple:
    """Changes whenever something snapshot() records does: cheap enough to
    work out every frame. Running clocks count once a second."""
    clocks = tuple(None if t is None else int(t) for t in (g.timeLeft[True], g.timeLeft[False]))
    return (g.m, g.browsing, g.reviewing, _settings(g), g.aiOn, tuple(g.new.moveLog), tuple(g.new.redoStack),
            clocks, g.gameEnded, g.gameOverText, g.forcedResult, g.saveFile, g.reviewResultText)


def snapshot(g) -> dict:
    """Everything needed to carry on where game window g is now."""
    side, level, clock, flip, sound = _settings(g)
    state = {'v': 1, 'screen': 'menu' if g.m else 'review' if g.reviewing else 'game', 'saves': g.browsing,
             'side': side, 'level': level, 'clock': clock, 'flip': flip, 'sound': sound}
    if state['screen'] == 'review':
        state['review'] = {'moves': g.reviewMoves, 'at': g.reviewIndex, 'result': g.reviewResultText}
    elif state['screen'] == 'game':
        over = [*g.gameOverText, g.forcedResult] if g.gameEnded and g.gameOverText else None
        state['game'] = {'pgn': sg.game_pgn(g.new, **g.saveDetails()),
                         'redo': g.new.redoStack,
                         'clockAt': {str(n): [t[True], t[False]] for n, t in g.clockAt.items()
                                     if t[True] is not None},
                         'over': over,
                         'saveFile': os.path.basename(g.saveFile) if g.saveFile else None}
    return state


def restore(g, state: dict):
    """Put game window g where snapshot() found it. Raises (ValueError,
    KeyError, TypeError...) if the state can't be used."""
    if state['v'] != 1 or state['screen'] not in ('menu', 'game', 'review'):
        raise ValueError("not a state this version understands")
    g.side, g.flip, g.sounds.enabled = bool(state['side']), bool(state['flip']), bool(state['sound'])
    g.setLevel(state['level'])
    g.clockSetting = int(state['clock']) % len(CLOCK_CHOICES)
    if state['screen'] == 'review':
        review = state['review']
        g.startReview([tuple(move) for move in review['moves']], review['result'])
        g.reviewStep(int(review['at']))
    elif state['screen'] == 'game':
        game = state['game']
        loaded = Board.fromPGN(game['pgn'])
        loaded.redoStack = [tuple(move) for move in game['redo']]
        g.resumeGame(loaded, sg.text_info(game['pgn']))
        g.clockAt.update({int(n): {True: white, False: black} for n, (white, black) in game['clockAt'].items()})
        if game['over']:
            # As it was, without the sound of the game ending again
            headline, detail, g.forcedResult = game['over']
            g.gameEnded, g.gameOverText = True, (headline, detail)
        if game['saveFile']:  # saved games are put back as files when the folder is first used
            path = os.path.join(sg.folder(g.saveDir), os.path.basename(game['saveFile']))
            g.saveFile = path if os.path.isfile(path) else None
    g.m = state['screen'] == 'menu'
    if state['saves']:
        g.openSaves()


def autosave(g):
    """Browser only: keep the current state in localStorage. Call it every
    frame; it only writes when something has changed."""
    window = _window()
    if window is None:
        return
    changes = _changes(g)
    if changes == getattr(g, 'liveSaved', None):
        return
    g.liveSaved = changes
    try:
        window.localStorage.setItem(KEY, json.dumps(snapshot(g)))
    except Exception:
        pass  # storage full or switched off: the game itself goes on


def resume(g) -> bool:
    """Browser only, at startup: if the site has just asked for the game to
    carry on in this tab, restore it and return True. Otherwise, or if that
    fails, g is left at a normal start (the menu)."""
    window = _window()
    if window is None:
        return False
    try:
        store = window.localStorage
        key = RESUME_PREFIX + str(window.location.pathname)
        age = float(window.Date.now()) - float(str(store.getItem(key)))  # no stamp: not a number
        if not 0 <= age < RESUME_MS:
            return False
        store.removeItem(key)
        text = str(store.getItem(KEY))
    except Exception:
        return False
    try:
        restore(g, json.loads(text))
        return True
    except Exception:
        g.newGame()     # whatever was half restored is dropped
        g.goToMenu()
        return False
