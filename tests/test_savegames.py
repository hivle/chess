"""Saved-games storage tests (no pygame needed)."""
import os
from game import Board
import savegames as sg


def play(*uci):
    b = Board()
    for m in uci:
        assert b.move(m[:2], m[2:4]), m
    return b


def test_save_list_load(tmp_path):
    path = sg.save_game(str(tmp_path), play('e2e4', 'e7e5'), white="Player", black="Computer (Easy)",
                        mode=1, playerWhite=True, timeControl=600, clocks=(590.0, 595.5))
    saves = sg.list_saves(str(tmp_path))
    assert [s.path for s in saves] == [path]
    info = saves[0]
    assert (info.white, info.black, info.moves, info.result) == ("Player", "Computer (Easy)", 2, "*")
    assert info.mode == 1 and info.playerWhite and info.timeControl == (600, 0)
    assert info.clocks == (590.0, 595.5)
    board, _ = sg.load_game(path)
    assert board.moveText() == '1. e4 e5'


def test_files_are_normal_pgn(tmp_path):
    path = sg.save_game(str(tmp_path), play('e2e4'))
    text = open(path).read()
    assert '[Time "' in text and '[Date "' in text and '1. e4 *' in text
    assert Board.fromPGN(text).moveText() == '1. e4'


def test_newest_first(tmp_path):
    a = sg.save_game(str(tmp_path), play('e2e4'))
    b = sg.save_game(str(tmp_path), play('d2d4'))
    # Make the first one clearly older by rewriting its Time header
    text = open(a).read()
    start = text.index('[Time "')
    end = text.index('"]', start)
    open(a, 'w').write(text[:start] + '[Time "00:00:00' + text[end:])
    assert [s.path for s in sg.list_saves(str(tmp_path))] == [b, a]


def test_overwrite_same_path(tmp_path):
    b = play('e2e4')
    path = sg.save_game(str(tmp_path), b)
    b.move('e7', 'e5')
    assert sg.save_game(str(tmp_path), b, path) == path
    saves = sg.list_saves(str(tmp_path))
    assert len(saves) == 1 and saves[0].moves == 2


def test_delete(tmp_path):
    path = sg.save_game(str(tmp_path), play('e2e4'))
    sg.delete_save(path)
    assert sg.list_saves(str(tmp_path)) == []


def test_old_single_save_is_moved_into_the_list(tmp_path):
    (tmp_path / 'saved_game.pgn').write_text(play('e2e4').toPGN())
    saves = sg.list_saves(str(tmp_path))
    assert len(saves) == 1 and not (tmp_path / 'saved_game.pgn').exists()


def test_unreadable_file_skipped(tmp_path):
    folder = sg.folder(str(tmp_path))
    with open(os.path.join(folder, 'broken.pgn'), 'wb') as f:
        f.write(b'\xff\xfe\x00garbage')
    sg.save_game(str(tmp_path), play('e2e4'))
    assert len(sg.list_saves(str(tmp_path))) == 1


def test_describe_and_result_text(tmp_path):
    sg.save_game(str(tmp_path), play('f2f3', 'e7e5', 'g2g4', 'd8h4'))
    info = sg.list_saves(str(tmp_path))[0]
    assert info.describe() == 'White vs Black, 2 moves' and info.resultText() == 'Black won'


def test_time_control_with_an_increment(tmp_path):
    path = sg.save_game(str(tmp_path), play('e2e4'), timeControl=(300, 3), clocks=(302.0, 300.0))
    with open(path) as f:
        assert '[TimeControl "300+3"]' in f.read()   # how PGN writes "5 minutes plus 3 seconds a move"
    assert sg.read_info(path).timeControl == (300, 3)
    # no increment, and no clock, are written as before
    assert '[TimeControl "600"]' in sg.game_pgn(play('e2e4'), timeControl=(600, 0))
    assert '[TimeControl "-"]' in sg.game_pgn(play('e2e4'))
