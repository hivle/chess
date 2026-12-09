"""GUI logic tests. They drive the real play class headless (no window) with a
fake mouse, so they need pygame but no display."""
import os
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
pytest.importorskip("pygame")

import play  # noqa: E402


@pytest.fixture
def g(tmp_path, monkeypatch):
    mouse = {'pos': (0, 0), 'down': False}
    monkeypatch.setattr(play.mouse, 'get_pos', lambda: mouse['pos'])
    monkeypatch.setattr(play.mouse, 'get_pressed', lambda *a: (mouse['down'], False, False))
    monkeypatch.setattr(play, 'SAVE_DIR', str(tmp_path))
    game = play.play(True)
    game.mouse = mouse
    game.m = False
    game.newGame()
    return game


def frames(g, n=1, dt=16):
    for _ in range(n):
        g.frame(dt)


def click(g, x, y):
    g.mouse['pos'] = (x, y)
    g.mouse['down'] = True
    frames(g)
    g.mouse['down'] = False
    frames(g)


def click_square(g, sq):
    x, y = g._squarePixel(sq, g._viewSide(g.side))
    click(g, x + g.square // 2, y + g.square // 2)


def test_move_by_clicking(g):
    click_square(g, 'e2')
    click_square(g, 'e4')
    assert g.new.moveText() == '1. e4'


def test_click_maps_correctly_after_resize(g):
    g.resize(1000, 700)
    assert g.ox > 0  # board centred in the wide window
    click_square(g, 'g1')
    assert g.selectedSquare == 'g1'


def test_window_has_a_minimum_size(g):
    g.resize(100, 100)
    assert g.width >= 320 and g.height >= 360


def test_resign_needs_confirmation(g):
    g.resign()
    assert not g.gameEnded
    g.resign()
    assert g.gameEnded and g.forcedResult == '0-1'


def test_two_player_draw_by_agreement(g):
    g.offerDraw()
    assert g.gameEnded and g.forcedResult == '1/2-1/2'


def test_ai_declines_early_draw(g):
    g.ai_depth = 1
    g.offerDraw()
    assert not g.gameEnded


def test_clock_runs_out(g):
    g.clockSetting = 1  # 5 minutes
    g.newGame()
    frames(g, 301, 1000)
    assert g.gameEnded and g.forcedResult == '0-1'
    assert 'time' in g.gameOverText[1]


def test_time_out_with_no_mating_material_is_draw(g):
    g.clockSetting = 1
    g.newGame()
    g.new.board = [['0'] * 8 for _ in range(8)]
    g.new.setValue('e1', 'K'); g.new.setValue('e8', 'k'); g.new.setValue('a2', 'P')
    g.timeLeft[True] = 0.01
    frames(g, 2)
    # White flagged, but Black has only a king and can never mate
    assert g.forcedResult == '1/2-1/2'


def test_undo_restores_clocks(g):
    g.clockSetting = 1
    g.newGame()
    frames(g, 10, 1000)
    click_square(g, 'e2'); click_square(g, 'e4')
    white_after = g.timeLeft[True]
    frames(g, 20, 1000)  # Black thinks 20s
    g.undo(g.side)
    # clocks go back to how they stood when that position arose (game start)
    assert g.timeLeft[True] == pytest.approx(300, abs=0.1)
    g.redo(g.side)
    assert g.timeLeft[True] == pytest.approx(white_after, abs=0.1)
    assert g.timeLeft[False] == pytest.approx(300, abs=0.1)


def test_save_and_load(g):
    for s, e in [('e2', 'e4'), ('e7', 'e5'), ('g1', 'f3')]:
        g.new.move(s, e)
    g.save()
    path = g.saveFile
    g.newGame()
    g.load(path)
    assert g.new.moveText() == '1. e4 e5 2. Nf3'


def test_load_restores_resignation(g):
    g.new.move('e2', 'e4')
    g.resign(); g.resign()  # 2-player: the side to move (Black) resigns
    assert g.forcedResult == '1-0'
    g.save()
    path = g.saveFile
    g.newGame()
    g.load(path)
    assert g.gameEnded and g.forcedResult == '1-0'


def test_load_opens_saved_games_screen(g):
    g.load()
    frames(g)
    assert g.browsing and g.saves == []


def test_status_bar_buttons_clickable(g):
    frames(g)
    # Save is the second button from the right
    pad = g.bar // 3
    x = g.width - pad
    for label in ['Load', 'Save']:
        w = g.small.render(label, True, (0, 0, 0)).get_width() + pad
        if label == 'Save':
            click(g, x - w // 2, g.size + g.bar // 2)
        x -= w + pad // 2
    assert g.saveFile and os.path.exists(g.saveFile)


def test_promotion_picker(g):
    b = g.new
    b.board = [['0'] * 8 for _ in range(8)]
    for sq, p in {'b7': 'P', 'e1': 'K', 'h8': 'k'}.items():
        b.setValue(sq, p)
    for k in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
        b.state[k] = False
    click_square(g, 'b7')
    click_square(g, 'b8')
    assert g.promoPending == ('b7', 'b8')
    # Picker column: Q on b8, then N on b7's screen cell
    click_square(g, 'b7')
    assert b.name('b8') == 'N'


def _game_over_button(g, label):
    """Centre of a button on the game-over screen, mirroring drawGameOver's layout."""
    frames(g)
    names = ("Review", "Menu", "Exit")
    cx, cy = g.ox + g.size // 2, g.oy + g.size // 2
    y = cy + 4 + g.small.get_height()  # below the detail line
    padX, padY, gap = g.square // 4, g.square // 8, g.square // 4
    widths = [g.medium.render(n, True, (0, 0, 0)).get_width() + padX * 2 for n in names]
    h = g.medium.get_height() + padY * 2
    x = cx - (sum(widths) + gap * (len(names) - 1)) // 2
    y += g.square // 3
    for n, w in zip(names, widths):
        if n == label:
            return x + w // 2, y + h // 2
        x += w + gap


def test_menu_button_after_resign(g):
    g.resign(); g.resign()
    click(g, *_game_over_button(g, "Menu"))
    assert g.m and g.running


def test_exit_button_after_resign(g):
    g.resign(); g.resign()
    click(g, *_game_over_button(g, "Exit"))
    assert not g.running


def _wait_review(g, timeout=20):
    import time
    t0 = time.time()
    while len(g.reviewResults) < len(g.reviewMoves) and time.time() - t0 < timeout:
        time.sleep(0.02)
    frames(g)


def test_review_button_after_game(g):
    for s, e in [('f2', 'f3'), ('e7', 'e5'), ('g2', 'g4'), ('d8', 'h4')]:  # fool's mate
        g.new.move(s, e)
    frames(g)
    assert g.gameEnded
    click(g, *_game_over_button(g, "Review"))
    assert g.reviewing and g.reviewIndex == 0
    _wait_review(g)
    labels = [r.label for r in g.reviewResults]
    assert len(labels) == 4
    assert labels[2] == "Blunder"  # 2. g4?? allows mate
    assert labels[3] == "Best"     # 2...Qh4#


def test_review_navigation(g):
    for s, e in [('e2', 'e4'), ('e7', 'e5'), ('g1', 'f3'), ('b8', 'c6')]:
        g.new.move(s, e)
    g.reviewCurrent()
    from pygame import event, KEYDOWN, K_RIGHT, K_LEFT, K_END, K_HOME
    for key, expected in [(K_RIGHT, 1), (K_RIGHT, 2), (K_LEFT, 1), (K_END, 4), (K_HOME, 0)]:
        event.post(event.Event(KEYDOWN, key=key))
        frames(g)
        assert g.reviewIndex == expected


def test_review_autoplay(g):
    for s, e in [('e2', 'e4'), ('e7', 'e5'), ('g1', 'f3')]:
        g.new.move(s, e)
    g.reviewCurrent()
    g.reviewTogglePlay()
    frames(g, 3, 1000)  # three simulated seconds
    assert g.reviewIndex == 3 and not g.reviewPlaying


def test_review_board_is_view_only(g):
    g.new.move('e2', 'e4')
    g.reviewCurrent()
    click_square(g, 'e2')
    click_square(g, 'e3')
    assert g.reviewIndex == 0 and g.new.name('e2') == 'P'


def test_review_from_saved_games(g):
    for s, e in [('e2', 'e4'), ('e7', 'e5')]:
        g.new.move(s, e)
    g.save()
    g.goToMenu()
    g.openSaves()
    g.reviewSave(g.saves[0])
    assert g.reviewing and g.reviewMoves == [('e2', 'e4', 'Q'), ('e7', 'e5', 'Q')]


def test_leaving_review_stops_it(g):
    g.new.move('e2', 'e4')
    g.reviewCurrent()
    g.goToMenu()
    assert not g.reviewing and g.m


# ── Saved games screen ────────────────────────────────────────────────

def _save_game(g, moves, **settings):
    g.newGame()
    for k, v in settings.items():
        setattr(g, k, v)
    for m in moves:
        g.new.move(m[:2], m[2:])
    g.save()
    return g.saveFile


def test_saving_again_updates_the_same_file(g):
    g.new.move('e2', 'e4')
    g.save()
    first = g.saveFile
    g.new.move('e7', 'e5')
    g.save()
    assert g.saveFile == first
    g.openSaves()
    assert len(g.saves) == 1 and g.saves[0].moves == 2


def test_each_new_game_gets_its_own_file(g):
    _save_game(g, ['e2e4'])
    _save_game(g, ['d2d4'])
    g.openSaves()
    assert len(g.saves) == 2


def test_list_shows_details(g):
    _save_game(g, ['e2e4', 'e7e5', 'g1f3'], ai_depth=3, side=True)
    g.openSaves()
    frames(g)
    info = g.saves[0]
    assert info.describe() == 'Player vs Computer (Hard), 2 moves'
    assert info.resultText() == 'In progress'
    assert info.saved.year >= 2024


def test_continue_restores_mode_side_and_clocks(g):
    g.clockSetting = 1  # 5 minutes
    path = _save_game(g, ['e2e4'], ai_depth=2, side=False)
    g.timeLeft = {True: 123.0, False: 200.0}
    g.save()
    g.ai_depth, g.side, g.clockSetting = 0, True, 0
    g.newGame()
    g.openSaves()
    frames(g)
    click(g, *g.saveButtons['Continue'].center)
    assert not g.browsing and not g.m
    assert g.ai_depth == 2 and g.side is False
    assert g.timeLeft[True] == 123.0 and g.timeLeft[False] == pytest.approx(200.0, abs=0.1)
    assert g.saveFile == path


def test_select_and_review_by_clicking(g):
    _save_game(g, ['e2e4'])
    _save_game(g, ['d2d4', 'd7d5'])
    g.openSaves()
    frames(g)
    older = next(i for i, s in enumerate(g.saves) if s.moves == 1)
    click(g, *g.saveRows[older].center)
    assert g.saveSel == older
    click(g, *g.saveButtons['Review'].center)
    assert g.reviewing and g.reviewMoves == [('e2', 'e4', 'Q')]


def test_delete_needs_two_presses(g):
    _save_game(g, ['e2e4'])
    g.openSaves()
    frames(g)
    click(g, *g.saveButtons['Delete'].center)
    assert len(g.saves) == 1  # first press only asks
    frames(g)
    click(g, *g.saveButtons['Confirm'].center)
    assert g.saves == [] and g.saveFile is None


def test_back_returns_to_the_game(g):
    g.new.move('e2', 'e4')
    g.openSaves()
    frames(g)
    click(g, *g.saveButtons['Back'].center)
    assert not g.browsing and not g.m and g.new.moveText() == '1. e4'


def test_keyboard_in_saved_games(g):
    _save_game(g, ['e2e4'])
    _save_game(g, ['d2d4'])
    g.openSaves()
    second = g.saves[1]
    from pygame import event, KEYDOWN, K_DOWN, K_RETURN
    event.post(event.Event(KEYDOWN, key=K_DOWN)); frames(g)
    assert g.saveSel == 1
    event.post(event.Event(KEYDOWN, key=K_RETURN)); frames(g)
    assert not g.browsing and g.saveFile == second.path


def test_many_saves_scroll(g):
    for i in range(15):
        _save_game(g, ['e2e4'])
    g.openSaves()
    frames(g)
    assert len(g.saves) == 15 and len(g.saveRows) < 15  # not all fit on screen
    from pygame import event, KEYDOWN, K_DOWN
    for _ in range(14):
        event.post(event.Event(KEYDOWN, key=K_DOWN))
    frames(g)
    assert g.saveSel == 14 and 14 in g.saveRows  # scrolled so the selection is visible


# ── Web version (pygbag): no threads, no Quit/Exit ────────────────────

@pytest.fixture
def web(g, monkeypatch):
    """The game as it behaves in a browser."""
    monkeypatch.setattr(play, 'WEB', True)
    monkeypatch.setattr(play, 'THREADS', False)
    return g


def test_web_ai_moves_without_threads(web):
    import threading
    web.ai_depth = 1
    web.newGame()
    web.new.move('e2', 'e4')
    before = threading.active_count()
    frames(web)                      # first frame: shows "AI thinking..."
    assert web.aiThinking() and not web.whiteTurn
    frames(web)                      # next frame: the AI moves
    assert web.whiteTurn and len(web.new.moveLog) == 2
    assert threading.active_count() == before  # no thread was started


def test_web_review_one_move_per_frame(web):
    for s, e in [('e2', 'e4'), ('e7', 'e5'), ('g1', 'f3')]:
        web.new.move(s, e)
    web.reviewCurrent()
    for expected in (1, 2, 3, 3):
        frames(web)
        assert len(web.reviewResults) == expected


def test_web_has_no_quit_or_exit(web):
    web.goToMenu()
    frames(web)
    assert 'Quit' not in web.menuButtons and 'AI Hard' in web.menuButtons
    web.newGame(); web.m = False
    web.resign(); web.resign()
    frames(web)
    # game-over panel offers Review and Menu only; clicking Menu still works
    assert web.gameEnded


def test_web_main_loop_is_async():
    import inspect
    assert inspect.iscoroutinefunction(play.main_async)


# ── Flip board (two players) and the AI's clock in the browser ────────

def test_flip_board_follows_the_side_to_move(g):
    g.flip = True
    assert g._viewSide(g.side) is True       # White to move: White at the bottom
    click_square(g, 'e2'); click_square(g, 'e4')
    assert g.new.moveText() == '1. e4'
    assert g._viewSide(g.side) is False      # now Black is at the bottom
    click_square(g, 'e7'); click_square(g, 'e5')  # clicks land on the flipped board
    assert g.new.moveText() == '1. e4 e5'


def test_flip_is_ignored_against_the_ai_and_in_review(g):
    g.flip = True
    g.ai_depth = 2
    g.new.move('e2', 'e4')
    assert g._viewSide(True) is True
    g.ai_depth = 0
    g.reviewCurrent()
    assert g._viewSide(True) is True


def test_flip_setting_in_menu_and_f_key(g):
    g.goToMenu(); frames(g)
    click(g, *g.menuButtons['Flip board: off'].center)
    assert g.flip
    g.m = False
    from pygame import event, KEYDOWN, K_f
    event.post(event.Event(KEYDOWN, key=K_f)); frames(g)
    assert not g.flip


def test_web_ai_thinking_time_goes_on_the_ai_clock(web, monkeypatch):
    import time as pytime
    real = play.best_move
    def slow(*a, **k):
        pytime.sleep(0.4)
        return real(*a, **k)
    monkeypatch.setattr(play, 'best_move', slow)
    web.clockSetting = 1; web.ai_depth = 1; web.newGame()
    web.new.move('e2', 'e4')
    frames(web)                # shows "AI thinking..."
    frames(web)                # the AI thinks (0.4 s) and moves inside this frame
    assert web.whiteTurn
    frames(web, 1, 420)        # next frame's dt includes the search
    assert web.timeLeft[False] < 299.7       # the AI paid for its thinking
    assert web.timeLeft[True] > 299.9        # the player didn't
