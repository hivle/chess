"""Carrying the game over to a new browser tab (livestate.py): the state is
saved to a fake localStorage and restored into a second, fresh game window."""
import json
import os
import types
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
pytest.importorskip("pygame")

import livestate  # noqa: E402
import play  # noqa: E402

PATH = '/chess/'
STAMP = livestate.RESUME_PREFIX + PATH


class FakeStorage:
    """localStorage: text in, text out, None for a key that isn't there."""

    def __init__(self):
        self.items, self.writes = {}, 0

    def getItem(self, key):
        return self.items.get(key)

    def setItem(self, key, value):
        self.items[key] = str(value)
        self.writes += 1

    def removeItem(self, key):
        self.items.pop(key, None)


@pytest.fixture
def browser(tmp_path, monkeypatch):
    """A fake browser window; browser.now is its clock (Date.now())."""
    window = types.SimpleNamespace(localStorage=FakeStorage(), now=1_700_000_000_000,
                                   location=types.SimpleNamespace(pathname=PATH))
    window.Date = types.SimpleNamespace(now=lambda: window.now)
    monkeypatch.setattr(livestate, '_window', lambda: window)
    monkeypatch.setattr(play, 'SAVE_DIR', str(tmp_path))
    mouse = {'pos': (0, 0), 'down': False}
    monkeypatch.setattr(play.mouse, 'get_pos', lambda: mouse['pos'])
    monkeypatch.setattr(play.mouse, 'get_pressed', lambda *a: (mouse['down'], False, False))
    return window


def new_tab(browser, age_ms=1000):
    """The site's button was pressed age_ms ago: start the game from nothing,
    as the new tab does. Returns (the game window, whether it carried on)."""
    browser.localStorage.setItem(STAMP, browser.now - age_ms)
    g = play.play(True)
    return g, livestate.resume(g)


def start(g, ai=False):
    g.aiOn = ai
    g.newGame()
    g.m = False


def moves(g, *uci):
    for m in uci:
        assert g.new.move(m[:2], m[2:4], promotion=m[4:] or 'Q'), m
    g.frame()


def saved(browser) -> dict:
    return json.loads(browser.localStorage.items[livestate.KEY])


def test_two_player_game_carries_over(browser):
    g = play.play(True)
    g.flip = True
    start(g)
    moves(g, 'e2e4', 'e7e5', 'g1f3')
    g2, resumed = new_tab(browser)
    assert resumed and not g2.m and not g2.gameEnded
    assert g2.new.moveText() == '1. e4 e5 2. Nf3'
    assert g2.ai_depth == 0 and g2.flip and not g2.whiteTurn
    assert g2.new.toFEN() == g.new.toFEN()
    assert STAMP not in browser.localStorage.items  # used once


def test_castling_and_en_passant_rights_survive(browser):
    g = play.play(True)
    start(g)
    moves(g, 'e2e4', 'a7a6', 'e4e5', 'd7d5')    # White may take en passant on d6
    g2, _ = new_tab(browser)
    assert g2.new.toFEN() == g.new.toFEN() and ' d6 ' in g2.new.toFEN()
    assert 'd6' in g2.new.legalFiltered('e5')[1]
    moves(g, 'e1e2')                            # and now White can't castle any more
    g3, _ = new_tab(browser)
    assert g3.new.toFEN() == g.new.toFEN() and ' kq ' in g3.new.toFEN()


def test_promotion_piece_survives(browser):
    g = play.play(True)
    start(g)
    moves(g, 'a2a4', 'b7b5', 'a4b5', 'a7a6', 'b5a6', 'b8c6', 'a6a7', 'a8b8', 'a7b8N')
    g2, _ = new_tab(browser)
    assert g2.new.name('b8') == 'N' and g2.new.moveText() == g.new.moveText()


def test_ai_game_keeps_level_side_and_clocks(browser):
    g = play.play(True)
    g.side, g.clockSetting = False, 1
    g.setLevel(7)
    start(g, ai=True)
    g.timeLeft = {True: 250.0, False: 280.5}
    g.new.move('e2', 'e4')   # the AI's (White's) move; now the player is to move
    g.frame(0)
    g2, resumed = new_tab(browser)
    assert resumed and g2.aiOn and g2.ai_level == 7 and g2.side is False and g2.clockSetting == 1
    assert g2.timeLeft == {True: 250.0, False: 280.5}
    assert g2.new.moveText() == '1. e4' and not g2._isAITurn(g2.side)


def test_ai_thinks_again_when_it_was_its_turn(browser, monkeypatch):
    monkeypatch.setattr(play, 'THREADS', False)   # as in the browser: search inside the frame
    g = play.play(True)
    g.setLevel(1)
    start(g, ai=True)
    g.new.move('e2', 'e4')
    livestate.autosave(g)    # saved before the AI's reply
    g2, _ = new_tab(browser)
    assert g2._isAITurn(g2.side) and len(g2.new.moveLog) == 1
    for _ in range(5):
        g2.frame()
    assert len(g2.new.moveLog) == 2


def test_undo_and_redo_carry_over(browser):
    g = play.play(True)
    g.clockSetting = 1
    start(g)
    moves(g, 'e2e4')
    g.frame(20_000)          # Black thinks for 20 seconds
    moves(g, 'e7e5')
    moves(g, 'g1f3')
    g.undo(g.side)
    g.frame(0)
    g2, _ = new_tab(browser)
    assert g2.new.moveText() == '1. e4 e5' and g2.timeLeft == pytest.approx(g.timeLeft, abs=0.1)
    assert g2.redo(g2.side) and g2.new.moveText() == '1. e4 e5 2. Nf3'
    g2.undo(g2.side); g2.undo(g2.side)
    assert g2.new.moveText() == '1. e4'
    assert g2.timeLeft[False] == pytest.approx(300, abs=0.1)   # Black's clock before those 20 seconds


def test_resigned_game_stays_over(browser):
    g = play.play(True)
    start(g)
    moves(g, 'e2e4')
    g.resign(); g.resign()
    g.frame()
    g2, _ = new_tab(browser)
    assert g2.gameEnded and g2.forcedResult == '1-0' and g2.gameOverText == ("White wins", "Black resigned")
    assert g2.sounds.played == []   # the end of the game isn't announced twice
    g2.frame()
    assert g2.gameEnded


def test_checkmate_stays_over(browser):
    g = play.play(True)
    start(g)
    moves(g, 'f2f3', 'e7e5', 'g2g4', 'd8h4')
    assert g.gameEnded
    g.frame()
    g2, _ = new_tab(browser)
    assert g2.gameEnded and g2.forcedResult is None and g2.gameOverText == ("Black wins", "by checkmate")


def test_menu_settings_carry_over(browser):
    g = play.play(True)
    g.side, g.flip, g.clockSetting, g.sounds.enabled = False, True, 2, False
    g.setLevel(9)
    g.frame()
    assert saved(browser)['screen'] == 'menu' and 'game' not in saved(browser)
    g2, resumed = new_tab(browser)
    assert resumed and g2.m
    assert (g2.side, g2.flip, g2.clockSetting, g2.sounds.enabled, g2.ai_level) == (False, True, 2, False, 9)


def test_review_carries_over(browser):
    g = play.play(True)
    start(g)
    moves(g, 'f2f3', 'e7e5', 'g2g4', 'd8h4')
    g.frame()
    g.reviewCurrent()
    g.reviewStep(3)
    g.frame()
    g2, resumed = new_tab(browser)
    g2.reviewToken += 1  # don't leave the analysis thread running after the test
    assert resumed and g2.reviewing and not g2.m
    assert g2.reviewIndex == 3 and len(g2.reviewMoves) == 4 and g2.reviewResultText == '0-1'
    assert g2.new.moveText() == '1. f3 e5 2. g4'
    g.stopReview()


def test_saved_games_screen_and_save_file_carry_over(browser):
    g = play.play(True)
    start(g)
    moves(g, 'e2e4')
    g.save()
    g.openSaves()
    g.frame()
    g2, _ = new_tab(browser)
    assert g2.browsing and len(g2.saves) == 1 and g2.saveFile == g.saveFile
    g2.closeSaves()
    assert not g2.m and g2.new.moveText() == '1. e4'


def test_writes_only_when_something_changed(browser):
    g = play.play(True)
    start(g)
    for _ in range(10):
        g.frame()
    assert browser.localStorage.writes == 1
    moves(g, 'e2e4')
    for _ in range(10):
        g.frame()
    assert browser.localStorage.writes == 2
    assert saved(browser)['screen'] == 'game' and '1. e4' in saved(browser)['game']['pgn']


def test_running_clock_is_written_once_a_second(browser):
    g = play.play(True)
    g.clockSetting = 1
    start(g)
    for _ in range(120):     # two seconds of frames
        g.frame(16)
    assert 2 <= browser.localStorage.writes <= 4


@pytest.mark.parametrize('stamp', [None, 'old', 'future', 'nonsense'])
def test_normal_start_without_a_fresh_stamp(browser, stamp):
    g = play.play(True)
    start(g)
    moves(g, 'e2e4')
    store = browser.localStorage
    if stamp is not None:
        store.setItem(STAMP, {'old': browser.now - 61_000, 'future': browser.now + 5000, 'nonsense': 'soon'}[stamp])
    g2 = play.play(True)
    assert not livestate.resume(g2)
    assert g2.m and g2.new.moveLog == []
    assert (STAMP in store.items) == (stamp is not None)   # only a stamp that is used is removed


@pytest.mark.parametrize('state', [None, 'not json', '{}', '[1, 2]', '{"v": 2, "screen": "game"}',
                                   'bad pgn', 'bad redo', 'bad review'])
def test_unusable_state_means_a_normal_start(browser, state):
    g = play.play(True)
    start(g)
    moves(g, 'e2e4', 'e7e5')
    store = browser.localStorage
    good = saved(browser)
    if state == 'bad pgn':
        good['game']['pgn'] = '1. e4 Qxh7 *'
    elif state == 'bad redo':
        good['game']['redo'] = 5
    elif state == 'bad review':
        good['screen'] = 'review'
    if state is None:
        del store.items[livestate.KEY]
    else:
        store.items[livestate.KEY] = json.dumps(good) if state.startswith('bad ') else state
    g2, resumed = new_tab(browser)
    assert not resumed and g2.m and not g2.reviewing and g2.new.moveLog == []
    g2.frame()   # and the menu works
    assert STAMP not in store.items


def test_nothing_happens_outside_a_browser(monkeypatch, tmp_path):
    monkeypatch.setattr(play, 'SAVE_DIR', str(tmp_path))
    assert livestate._window() is None
    g = play.play(True)
    g.frame()
    assert not hasattr(g, 'liveSaved') and not livestate.resume(g) and g.m
