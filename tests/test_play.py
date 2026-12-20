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
    assert info.describe() == 'Player vs Computer (level 6), 2 moves'  # Hard = level 6 on the dial
    assert info.level == 6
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



# ── Flip board (two players) ──────────────────────────────────────────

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


def test_menu_switches_stay_clear_of_the_buttons(g):
    g.goToMenu()
    for size in [(600, 637), (760, 760), (420, 560), (1000, 700)]:
        g.resize(*size)
        frames(g)
        names = ('Play AI', '2 Player', 'Saved Games', 'Quit')
        modes = [r for k, r in g.menuButtons.items() if k in names]
        others = [r for k, r in g.menuButtons.items() if k not in names]   # 4 switches + the dial
        assert len(modes) == 4 and len(others) == 5, size
        assert not any(a.colliderect(b) for a in others for b in modes), size
        assert all(r.top >= 0 for r in others), size   # nothing pushed off the top


# ── The AI difficulty dial ────────────────────────────────────────────

def test_dial_turns_by_clicking_a_mark(g):
    g.goToMenu(); frames(g)
    assert g.ai_level == play.ai.DEFAULT_LEVEL
    for level in (5, 1, 6, 2):
        click(g, *g.dialMarks[level])
        assert g.ai_level == level


def test_dial_turns_with_wheel_and_arrow_keys(g):
    from pygame import event, KEYDOWN, MOUSEWHEEL, K_LEFT, K_RIGHT
    g.goToMenu(); g.setLevel(3); frames(g)
    event.post(event.Event(KEYDOWN, key=K_RIGHT)); frames(g)
    assert g.ai_level == 4
    event.post(event.Event(KEYDOWN, key=K_LEFT)); event.post(event.Event(KEYDOWN, key=K_LEFT)); frames(g)
    assert g.ai_level == 2
    event.post(event.Event(MOUSEWHEEL, x=0, y=1)); frames(g)
    assert g.ai_level == 3
    g.setLevel(6)
    event.post(event.Event(KEYDOWN, key=K_RIGHT)); frames(g)
    assert g.ai_level == 6           # stops at the ends
    g.setLevel(1)
    event.post(event.Event(MOUSEWHEEL, x=0, y=-1)); frames(g)
    assert g.ai_level == 1


def test_play_ai_starts_a_game_at_the_dial_level(g, monkeypatch):
    seen = {}

    def fake_best_move(board, *a, **k):
        seen.update(k)
        return ('e7', 'e5')
    monkeypatch.setattr(play, 'best_move', fake_best_move)
    g.goToMenu(); frames(g)
    click(g, *g.dialMarks[5])
    click(g, *g.menuButtons['Play AI'].center)
    assert not g.m and g.aiOn and g.ai_level == 5 and g.ai_depth == 3   # level 5 counts as Hard
    click_square(g, 'e2'); click_square(g, 'e4')
    import time
    for _ in range(100):
        frames(g)
        if g.whiteTurn:
            break
        time.sleep(0.01)
    assert seen.get('level') == 5 and g.new.moveText() == '1. e4 e5'


def test_two_player_button_turns_the_ai_off(g):
    g.ai_depth = 3
    g.goToMenu(); frames(g)
    click(g, *g.menuButtons['2 Player'].center)
    assert not g.m and not g.aiOn and g.ai_depth == 0
    assert g.ai_level == 6           # the dial keeps its setting for next time


def test_old_three_step_setting_maps_onto_the_dial(g):
    for depth, level in ((1, 2), (2, 4), (3, 6)):
        g.ai_depth = depth
        assert g.ai_level == level and g.ai_depth == depth
    g.setLevel(5)
    g.ai_depth = 3                   # already a Hard level: the dial isn't moved
    assert g.ai_level == 5


def test_saved_game_remembers_the_level(g):
    g.ai_depth = 2
    g.setLevel(5)
    g.newGame()
    g.new.move('e2', 'e4')
    g.save()
    path = g.saveFile
    g.setLevel(1); g.ai_depth = 0
    g.load(path)
    assert g.aiOn and g.ai_level == 5
    # A game saved when the dial had ten levels has no "AILevels" line: its
    # level is read on the old scale (8 of 10 was the one-second level)
    with open(path) as f:
        text = f.read().replace('[AILevel "5"]', '[AILevel "8"]').replace('[AILevels "6"]\n', '')
    with open(path, 'w') as f:
        f.write(text)
    g.setLevel(1); g.ai_depth = 0
    g.load(path)
    assert g.aiOn and g.ai_level == 6


# ── Sound effects ─────────────────────────────────────────────────────

def test_each_kind_of_move_has_its_sound():
    import ui_sound
    kinds = {'e4': 'move', 'Nf3': 'move', 'exd5': 'capture', 'Nxe5': 'capture', 'O-O': 'castle',
             'O-O-O': 'castle', 'e8=Q': 'promote', 'Qh5+': 'check', 'Qxf7#': 'check', 'bxa8=N+': 'check'}
    assert {san: ui_sound.for_move(san) for san in kinds} == kinds
    for name in ui_sound.NAMES:
        assert os.path.isfile(os.path.join(play.HERE, 'sounds', name + '.ogg')), name


def test_moves_make_sounds_and_mate_ends_with_the_end_sound(g):
    g.ai_depth = 0; g.newGame(); g.m = False
    frames(g)
    assert g.sounds.played == []            # a fresh board is silent
    click_square(g, 'f2'); click_square(g, 'f3')
    assert g.sounds.played == ['move']
    click_square(g, 'e7'); click_square(g, 'e5')
    click_square(g, 'g2'); click_square(g, 'g4')
    click_square(g, 'd8'); click_square(g, 'h4')
    assert g.sounds.played == ['move', 'move', 'move', 'check', 'end']


def test_undo_is_silent_and_redo_sounds_again(g):
    from pygame import event, KEYDOWN, K_LEFT, K_RIGHT
    g.ai_depth = 0; g.newGame(); g.m = False
    frames(g)
    click_square(g, 'e2'); click_square(g, 'e4')
    click_square(g, 'd7'); click_square(g, 'd5')
    click_square(g, 'e4'); click_square(g, 'd5')
    assert g.sounds.played == ['move', 'move', 'capture']
    event.post(event.Event(KEYDOWN, key=K_LEFT)); frames(g, 2)
    assert g.sounds.played == ['move', 'move', 'capture']
    event.post(event.Event(KEYDOWN, key=K_RIGHT)); frames(g, 2)
    assert g.sounds.played == ['move', 'move', 'capture', 'capture']


def test_sound_can_be_switched_off(g):
    from pygame import event, KEYDOWN, K_m
    g.goToMenu(); frames(g)
    click(g, *g.menuButtons['Sound: on'].center)
    assert not g.sounds.enabled and 'Sound: off' in g.menuButtons
    g.ai_depth = 0; g.newGame(); g.m = False
    frames(g)
    click_square(g, 'e2'); click_square(g, 'e4')
    assert g.sounds.played == []
    event.post(event.Event(KEYDOWN, key=K_m)); frames(g)   # M switches it back on
    click_square(g, 'e7'); click_square(g, 'e5')
    assert g.sounds.enabled and g.sounds.played == ['move']


def test_no_sound_device_is_not_an_error(g, monkeypatch):
    import pygame
    def broken(*a, **k):
        raise pygame.error("no audio device")
    monkeypatch.setattr(pygame.mixer, 'get_init', lambda: None)
    monkeypatch.setattr(pygame.mixer, 'init', broken)
    g.sounds._loaded = None
    g.sounds.play('move')
    assert g.sounds._loaded == {}


# ── Opening names ─────────────────────────────────────────────────────

def test_window_title_names_the_opening(g):
    g.ai_depth = 0; g.newGame(); g.m = False
    frames(g)
    assert g.caption == "Chess"
    click_square(g, 'e2'); click_square(g, 'e4')
    click_square(g, 'c7'); click_square(g, 'c5')
    assert g.caption == "Chess  |  Sicilian Defence  |  1. e4 c5"
    click_square(g, 'a2'); click_square(g, 'a3')      # out of the book: the name stays
    assert g.caption.startswith("Chess  |  Sicilian Defence  |  ")
    g.undo(g.side); frames(g); g.undo(g.side); frames(g)
    assert g.caption == "Chess  |  King's Pawn Opening  |  1. e4"


# ── Drag to move ──────────────────────────────────────────────────────────

def _centre(g, sq):
    x, y = g._squarePixel(sq, g._viewSide(g.side))
    return x + g.square // 2, y + g.square // 2


def press_on(g, sq):
    """Press the mouse button on a square and keep it held."""
    g.mouse['pos'] = _centre(g, sq)
    g.mouse['down'] = True
    frames(g)


def move_to(g, pos):
    g.mouse['pos'] = pos
    frames(g, 2)


def release(g):
    g.mouse['down'] = False
    frames(g, 2)


def drag(g, start, end):
    """Press on one square, move the mouse to another, let go."""
    press_on(g, start)
    move_to(g, _centre(g, end))
    release(g)


def test_drag_a_pawn_two_squares(g):
    press_on(g, 'e2')
    assert g.selectedSquare == 'e2' and not g.dragging      # pressed, not yet moved
    assert sorted(g.tempresult) == ['e3', 'e4']             # the same hints as a click
    move_to(g, _centre(g, 'e4'))
    assert g.dragging and g.new.moveText() == ''            # lifted, nothing played yet
    release(g)
    assert g.new.moveText() == '1. e4'
    assert not g.dragging and g.dragFrom == '' and not g.isSelected


def test_dragged_piece_is_drawn_at_the_mouse(g):
    press_on(g, 'e2')
    x, y = _centre(g, 'e2')
    piece_pixel = g.screen.get_at((x, y))[:3]
    cx, cy = _centre(g, 'e5')
    empty_e5 = g.screen.get_at((cx, cy))[:3]
    move_to(g, (cx, cy))
    assert g.screen.get_at((cx, cy))[:3] == piece_pixel     # the pawn is under the mouse
    assert g.screen.get_at((x, y))[:3] != piece_pixel       # and its own square shows empty
    release(g)                                              # e5 is not a legal move: back it goes
    assert g.screen.get_at((x, y))[:3] == piece_pixel
    assert g.screen.get_at((cx, cy))[:3] == empty_e5


def test_drag_to_an_illegal_square_puts_the_piece_back(g):
    drag(g, 'e2', 'e5')
    assert g.new.moveText() == '' and g.new.name('e2') == 'P'
    assert not g.dragging and g.dragFrom == ''
    assert g.selectedSquare == 'e2'          # still selected...
    click_square(g, 'e4')                    # ...so a click can finish the move
    assert g.new.moveText() == '1. e4'


def test_drag_off_the_board_puts_the_piece_back(g):
    press_on(g, 'e2')
    move_to(g, (g.width - 5, g.height - 5))  # over the status bar
    release(g)
    assert g.new.moveText() == '' and g.selectedSquare == 'e2' and not g.dragging
    assert not g.gameEnded and g.toastText is None   # no button was pressed by letting go there


def test_a_small_wobble_is_a_click_not_a_drag(g):
    press_on(g, 'e2')
    x, y = _centre(g, 'e2')
    move_to(g, (x + 2, y - 2))
    assert not g.dragging
    release(g)
    assert g.selectedSquare == 'e2' and g.new.moveText() == ''
    click_square(g, 'e2')                    # clicking the selected piece again keeps it selected
    assert g.selectedSquare == 'e2'
    click_square(g, 'e4')
    assert g.new.moveText() == '1. e4'


def test_drag_back_onto_its_own_square_is_just_a_click(g):
    press_on(g, 'g1')
    move_to(g, _centre(g, 'g3'))
    assert g.dragging
    move_to(g, _centre(g, 'g1'))
    release(g)
    assert g.new.moveText() == '' and g.selectedSquare == 'g1'


def test_drag_a_capture_and_drag_on_a_flipped_board(g):
    g.flip = True
    drag(g, 'e2', 'e4')
    drag(g, 'd7', 'd5')                      # Black's turn: the board is the other way up
    drag(g, 'e4', 'd5')
    assert g.new.moveText() == '1. e4 d5 2. exd5'


def test_drag_promotion_opens_the_picker(g):
    b = g.new
    b.board = [['0'] * 8 for _ in range(8)]
    for sq, p in {'b7': 'P', 'e1': 'K', 'h8': 'k'}.items():
        b.setValue(sq, p)
    for k in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
        b.state[k] = False
    drag(g, 'b7', 'b8')
    assert g.promoPending == ('b7', 'b8') and b.name('b7') == 'P'
    drag(g, 'e1', 'e2')                      # no dragging while the picker is open: this cancels it
    assert g.promoPending is None and b.name('e1') == 'K' and not g.dragging
    drag(g, 'b7', 'b8')
    click_square(g, 'b7')                    # second cell of the picker: the knight
    assert b.name('b8') == 'N'


def test_no_drag_on_the_computers_turn(g, monkeypatch):
    import threading
    thinking = threading.Event()
    monkeypatch.setattr(play, 'best_move', lambda *a, **k: thinking.wait(5) and None)
    g.ai_depth = 2
    g.side = False                           # you are Black; White (the AI) is to move
    drag(g, 'e2', 'e4')
    assert g.new.moveText() == '' and g.dragFrom == '' and not g.isSelected
    drag(g, 'e7', 'e5')                      # nor your own pieces before it is your move
    assert g.new.moveText() == '' and g.dragFrom == '' and not g.isSelected
    thinking.set()


def test_no_drag_of_the_opponents_pieces_or_after_the_game(g):
    drag(g, 'e7', 'e5')                      # White to move
    assert g.new.moveText() == '' and g.dragFrom == ''
    g.resign(); g.resign()
    drag(g, 'e2', 'e4')
    assert g.new.moveText() == '' and g.dragFrom == '' and not g.dragging


def test_no_drag_in_review(g):
    g.new.move('e2', 'e4')
    g.reviewCurrent()
    drag(g, 'd2', 'd4')
    assert g.reviewIndex == 0 and g.new.name('d2') == 'P' and g.dragFrom == ''


def _key(key):
    play.event.post(play.event.Event(play.KEYDOWN, key=key))


def test_right_click_cancels_a_drag(g):
    press_on(g, 'e2')
    move_to(g, _centre(g, 'e4'))
    play.event.post(play.event.Event(play.MOUSEBUTTONDOWN, button=3, pos=g.mouse['pos']))
    frames(g)
    assert not g.dragging and g.dragFrom == '' and not g.isSelected
    release(g)                               # letting go afterwards plays nothing
    assert g.new.moveText() == ''
    drag(g, 'e2', 'e4')                      # and the next drag works as usual
    assert g.new.moveText() == '1. e4'


def test_escape_cancels_a_drag_without_leaving_the_game(g):
    press_on(g, 'e2')
    move_to(g, _centre(g, 'e4'))
    _key(play.K_ESCAPE)
    frames(g)
    assert not g.dragging and not g.m and g.selectedSquare == 'e2'
    release(g)
    assert g.new.moveText() == ''
    _key(play.K_ESCAPE)                      # with nothing being dragged, Escape is the menu as before
    frames(g)
    assert g.m


@pytest.mark.parametrize('gone', ['WINDOWFOCUSLOST', 'WINDOWLEAVE'])
def test_losing_the_window_cancels_a_drag(g, gone):
    press_on(g, 'e2')
    move_to(g, _centre(g, 'e4'))
    play.event.post(play.event.Event(getattr(play.pygame, gone)))
    frames(g)
    assert not g.dragging and g.dragFrom == ''
    release(g)
    assert g.new.moveText() == '' and g.selectedSquare == 'e2'


def test_undo_or_the_menu_mid_drag_leaves_nothing_stuck(g):
    drag(g, 'e2', 'e4')
    press_on(g, 'e7')
    move_to(g, _centre(g, 'e5'))
    _key(play.K_LEFT)                        # undo while holding a piece
    frames(g)
    assert g.new.moveText() == '' and not g.dragging and g.dragFrom == ''
    release(g)
    assert g.new.moveText() == ''
    press_on(g, 'e2')
    move_to(g, _centre(g, 'e4'))
    _key(play.K_q)                           # to the menu while holding a piece
    frames(g)
    assert g.m and g.dragFrom == '' and not g.dragging
    g.mouse['down'] = False
    g.m = False                              # back in the same game: the old drag must not drop now
    frames(g, 2)
    assert g.new.moveText() == ''


# ── Clocks with an increment; the menu keeps still ────────────────────

def test_clock_choices_and_their_labels():
    from ui_common import CLOCK_CHOICES, clock_label
    assert [clock_label(c) for c in CLOCK_CHOICES] == [
        'Clock: off', 'Clock: 5 min', 'Clock: 10 min', 'Clock: 3 min +2', 'Clock: 5 min +3', 'Clock: 10 min +5']


def test_increment_is_added_after_each_move(g):
    g.ai_depth = 0
    g.clockSetting = 4   # 5 minutes + 3 seconds a move
    g.newGame(); g.m = False
    frames(g, 10, 1000)                                  # White thinks for 10 seconds
    click_square(g, 'e2'); click_square(g, 'e4')
    frames(g, 1, 0)
    assert 292.9 < g.timeLeft[True] < 293.1              # 300 - 10 + 3
    assert g.timeLeft[False] == pytest.approx(300, abs=0.2)   # Black gets nothing for White's move
    frames(g, 4, 1000)
    click_square(g, 'e7'); click_square(g, 'e5')
    frames(g, 1, 0)
    assert 298.8 < g.timeLeft[False] < 299.2             # 300 - 4 + 3
    assert 292.8 < g.timeLeft[True] < 293.1
    # Undo puts the clocks back as they were when Black's turn began
    g.undo(g.side); frames(g, 1, 0)
    assert g.new.moveText() == '1. e4'
    assert g.timeLeft[False] == pytest.approx(300, abs=0.2) and 292.8 < g.timeLeft[True] < 293.1
    # and redo plays the move again, with its increment
    g.redo(g.side); frames(g, 1, 0)
    assert 298.8 < g.timeLeft[False] < 299.2


def test_no_increment_on_a_plain_clock(g):
    g.ai_depth = 0
    g.clockSetting = 1   # 5 minutes
    g.newGame(); g.m = False
    click_square(g, 'e2'); click_square(g, 'e4')
    frames(g, 1, 0)
    assert g.timeLeft[True] <= 300


def test_saved_game_remembers_its_increment(g):
    g.ai_depth = 0
    g.clockSetting = 5   # 10 minutes + 5
    g.newGame(); g.m = False
    click_square(g, 'e2'); click_square(g, 'e4')
    frames(g, 1, 0)
    g.save()
    path = g.saveFile
    g.clockSetting = 0
    g.load(path)
    assert g.clockSetting == 5 and g.clockIncrement() == 5 and g.timeLeft[True] > 600


def test_menu_stays_still_when_a_switch_changes(g):
    """Each switch says different things ("Flip board: on" / "off", six
    clocks) of different widths. Changing one must not move the others."""
    g.goToMenu()
    for size in [(600, 637), (760, 760), (420, 560), (1000, 700)]:
        g.resize(*size)
        g.flip, g.side, g.clockSetting, g.sounds.enabled = False, True, 0, True
        frames(g)

        def tops():
            frames(g)
            return sorted(r.top for k, r in g.menuButtons.items()
                          if k.split(':')[0] in ('Clock', 'Flip board', 'Sound') or k.startswith('Play as')) \
                + [g.menuButtons['AI level'].top]
        before = tops()
        for change in (lambda: setattr(g, 'flip', True), lambda: setattr(g, 'side', False),
                       lambda: setattr(g.sounds, 'enabled', False)):
            change()
            assert tops() == before, size
        for clock in range(6):
            g.clockSetting = clock
            assert tops() == before, (size, clock)


# ── Saving from Game Review ───────────────────────────────────────────

def _finish_two_player_game(g, moves):
    g.ai_depth = 0; g.newGame(); g.m = False
    for m in moves:
        assert g.new.move(m[:2], m[2:4])
    frames(g)


def test_save_during_review_saves_the_whole_game(g):
    from pygame import event, KEYDOWN, K_s, K_LEFT
    import savegames as sg
    _finish_two_player_game(g, ['f2f3', 'e7e5', 'g2g4', 'd8h4'])
    assert g.gameEnded
    g.reviewCurrent(); frames(g)
    g.reviewStep(2)                                    # stepped to move 2 of 4
    click(g, *g.reviewButtons['Save'].center)
    assert g.toastText == "Game saved"
    saves = sg.list_saves(g.saveDir)
    assert len(saves) == 1 and saves[0].moves == 4 and saves[0].result == '0-1'
    board, _ = sg.load_game(saves[0].path)
    assert board.moveText() == '1. f3 e5 2. g4 Qh4#'   # all of it, not just what is on screen
    assert g.reviewIndex == 2 and g.reviewing            # the review carries on where it was
    # S saves again into the same file
    event.post(event.Event(KEYDOWN, key=K_LEFT)); event.post(event.Event(KEYDOWN, key=K_s)); frames(g)
    assert len(sg.list_saves(g.saveDir)) == 1


def test_review_save_keeps_a_resignation_and_the_players(g):
    import savegames as sg
    g.ai_depth = 3; g.side = True
    g.newGame(); g.m = False
    g.new.move('e2', 'e4')
    g.resign(); g.resign()
    assert g.gameEnded and g.forcedResult == '0-1'
    g.reviewCurrent(); frames(g)
    g.saveReview()
    info = sg.list_saves(g.saveDir)[0]
    assert info.result == '0-1' and info.white == 'Player' and info.black.startswith('Computer')
    assert info.level == g.ai_level


def test_review_save_updates_a_game_saved_while_playing(g):
    import savegames as sg
    g.ai_depth = 0; g.newGame(); g.m = False
    g.new.move('e2', 'e4')
    g.save()                                            # saved after one move
    for m in ['e7e5', 'g1f3']:
        g.new.move(m[:2], m[2:])
    g.reviewCurrent(); frames(g)
    g.saveReview()
    saves = sg.list_saves(g.saveDir)
    assert len(saves) == 1 and saves[0].moves == 3      # the same save, now with all three moves


def test_review_from_saved_games_is_not_saved_twice(g):
    import savegames as sg
    _finish_two_player_game(g, ['e2e4', 'e7e5'])
    g.save()
    g.openSaves(); frames(g)
    click(g, *g.saveButtons['Review'].center)
    assert g.reviewing
    g.saveReview()
    assert g.toastText == "This game is already in Saved Games" and len(sg.list_saves(g.saveDir)) == 1
