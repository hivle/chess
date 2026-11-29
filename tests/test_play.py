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
    monkeypatch.setattr(play, 'SAVE_FILE', str(tmp_path / 'test.pgn'))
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
    x, y = g._squarePixel(sq, g.side)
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
    g.newGame()
    g.load()
    assert g.new.moveText() == '1. e4 e5 2. Nf3'


def test_load_restores_resignation(g):
    g.new.move('e2', 'e4')
    g.resign(); g.resign()  # 2-player: the side to move (Black) resigns
    assert g.forcedResult == '1-0'
    g.save()
    g.newGame()
    g.load()
    assert g.gameEnded and g.forcedResult == '1-0'


def test_load_missing_file(g):
    g.load()
    assert 'No saved game' in g.toastText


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
    assert os.path.exists(play.SAVE_FILE)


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
    """Centre of a button on the game-over screen, found by colour-free maths
    mirroring drawGameOver's layout."""
    frames(g)
    cx, cy = g.ox + g.size // 2, g.oy + g.size // 2
    y = cy + 4 + g.small.get_height()  # headline detail line
    padX, padY, gap = g.square // 4, g.square // 8, g.square // 4
    labels = [g.medium.render(l, True, (0, 0, 0)) for l in ("Menu", "Exit")]
    widths = [s.get_width() + padX * 2 for s in labels]
    h = labels[0].get_height() + padY * 2
    x = cx - (sum(widths) + gap) // 2
    y += g.square // 3
    if label == "Exit":
        x += widths[0] + gap
        return x + widths[1] // 2, y + h // 2
    return x + widths[0] // 2, y + h // 2


def test_menu_button_after_resign(g):
    g.resign(); g.resign()
    click(g, *_game_over_button(g, "Menu"))
    assert g.m and g.running


def test_exit_button_after_resign(g):
    g.resign(); g.resign()
    click(g, *_game_over_button(g, "Exit"))
    assert not g.running
