"""The engine as a UCI program (native/uci.cc): the standard interface chess
GUIs and other engines use. Built here if it isn't there yet."""
import os
import subprocess

import pytest

import build_engine
import bench_elo
from game import Board


@pytest.fixture(scope='module')
def program():
    path = os.path.join(build_engine.OUT_DIR, build_engine.uci_name())
    if not os.path.isfile(path):
        path = build_engine.build_uci()
    return path


def talk(program, *lines) -> list[str]:
    """Send the lines (then quit) and return everything the engine printed."""
    done = subprocess.run([program], input='\n'.join(lines) + '\nquit\n', capture_output=True, text=True, timeout=60)
    assert done.returncode == 0
    return done.stdout.splitlines()


def best(output) -> str:
    return [line for line in output if line.startswith('bestmove ')][-1].split()[1]


def test_introduces_itself(program):
    out = talk(program, 'uci', 'isready')
    assert 'uciok' in out and 'readyok' in out
    assert any(line.startswith('id name') for line in out)
    assert 'option name OwnBook type check default false' in out


def test_plays_a_legal_move_after_the_given_moves(program):
    out = talk(program, 'position startpos moves e2e4 e7e5 g1f3', 'go depth 4')
    move = best(out)
    board = Board()
    for m in ('e2e4', 'e7e5', 'g1f3'):
        board.move(m[:2], m[2:])
    assert board.isLegal(move[:2], move[2:4])
    assert any(line.startswith('info depth 4 ') for line in out)


def test_position_from_fen_and_mate_in_one(program):
    out = talk(program, 'position fen 7k/5ppp/8/8/8/8/8/R3K3 w - - 0 1', 'go depth 3')
    assert best(out) == 'a1a8'


def test_promotion_is_written_with_its_piece(program):
    out = talk(program, 'position fen 8/1P5k/8/8/8/8/8/4K3 w - - 0 1', 'go depth 3')
    assert best(out) == 'b7b8q'
    # and read: the pawn promotes to a knight, then Black must answer
    out = talk(program, 'position fen 8/1P5k/8/8/8/8/8/4K3 w - - 0 1 moves b7b8n', 'go depth 2')
    assert best(out)[:2] == 'h7'


def test_no_move_when_the_game_is_over(program):
    out = talk(program, 'position startpos moves f2f3 e7e5 g2g4 d8h4', 'go depth 2')
    assert best(out) == '0000'


def test_score_is_from_the_side_to_move(program):
    # Black is a queen down and it is Black's turn: the score must be negative
    out = talk(program, 'position fen 4k3/8/8/8/8/8/8/3QK3 b - - 0 1', 'go depth 2')
    info = [line for line in out if line.startswith('info depth')][-1].split()
    assert int(info[info.index('cp') + 1]) < -500


def test_own_book_answers_at_once(program):
    out = talk(program, 'setoption name OwnBook value true', 'position startpos moves e2e4', 'go movetime 2000')
    assert any(line.startswith('info depth 0 ') for line in out) and len(best(out)) == 4


def test_bad_input_is_reported_not_fatal(program):
    out = talk(program, 'position startpos moves e2e5', 'nonsense', 'position fen rubbish', 'isready')
    assert 'readyok' in out and any('illegal move e2e5' in line for line in out)


def test_rating_estimate_arithmetic():
    # Scoring 50% against 1800 means 1800; 75% means about 190 points more
    rating, margin = bench_elo.estimate({1800: [1, 0] * 20})
    assert abs(rating - 1800) < 1 and 80 < margin < 130
    rating, _ = bench_elo.estimate({1800: [1, 1, 1, 0] * 10})
    assert 1980 < rating < 2000
    # Results against several ratings are pooled
    rating, _ = bench_elo.estimate({1600: [1] * 9 + [0], 2000: [0] * 9 + [1]})
    assert abs(rating - 1800) < 1


def test_quit_lets_a_limited_search_finish_but_ends_an_endless_one(program):
    # "go depth N" then "quit" straight away, as a script sends them: the answer still comes
    out = talk(program, 'position startpos', 'go depth 7')
    assert any(line.startswith('info depth 7 ') for line in out)
    # an endless search is stopped, however early the quit (or stop) arrives
    for _ in range(5):
        assert len(best(talk(program, 'position startpos', 'go infinite'))) == 4
        assert len(best(talk(program, 'position startpos', 'go infinite', 'stop'))) == 4
