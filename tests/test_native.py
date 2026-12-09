"""Tests for the C++ engine integration: the C wrapper, the two rules backends
agreeing with each other, and the C++ AI. Skipped when the library isn't built
(`python build_engine.py`)."""
import contextlib
import random
import threading
import time

import pytest

import ai
import game
from game import Board

engine_native = pytest.importorskip("engine_native")
pytestmark = pytest.mark.skipif(not engine_native.available(),
                                reason=f"C++ engine not built: {engine_native.load_error()}")

sq = engine_native.square_index
name = engine_native.square_name


@contextlib.contextmanager
def backend(which):
    """Temporarily switch the rules backend."""
    before = game.backend()
    game.set_backend(which)
    try:
        yield
    finally:
        game.set_backend(before)


# ── The C wrapper ─────────────────────────────────────────────────────

def test_squares():
    assert sq('a8') == 0 and sq('h8') == 7 and sq('a1') == 56 and sq('h1') == 63
    assert all(sq(name(i)) == i for i in range(64))


@pytest.mark.parametrize("fen, depth, expected", [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 4, 197281),
    # "Kiwipete": castling, en passant, promotions and pins all at once
    ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 4, 43238),
])
def test_perft_through_the_wrapper(fen, depth, expected):
    assert engine_native.Game(fen).perft(depth) == expected


def test_move_revert_and_fen_round_trip():
    g = engine_native.Game()
    start = g.fen()
    assert g.move(sq('e2'), sq('e4')) and g.move(sq('c7'), sq('c5'))
    assert g.fen() == "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    assert not g.move(sq('e4'), sq('e6'))          # illegal: nothing changes
    assert g.revert() and g.revert() and not g.revert()
    assert g.fen() == start
    assert not g.set_fen("not a position") and g.fen() == start
    with pytest.raises(ValueError):
        engine_native.Game("8/8/8/8/8/8/8/8 w - - 0 1")  # no kings


def test_legal_moves_and_result():
    g = engine_native.Game()
    quiet, captures = g.legal_from(sq('g1'))
    assert sorted(name(i) for i in quiet) == ['f3', 'h3'] and captures == []
    assert len(g.legal_all()) == 20 and g.has_legal_move()
    for s, e in [('f2', 'f3'), ('e7', 'e5'), ('g2', 'g4'), ('d8', 'h4')]:  # fool's mate
        assert g.move(sq(s), sq(e))
    assert g.result() == engine_native.BLACK_WINS and g.in_check(True) and not g.has_legal_move()


# ── Both rules backends give the same answers ─────────────────────────

def snapshot(b):
    turn = b.state["whiteTurn"]
    moves = {}
    for r in range(8):
        for c in range(8):
            s = b.chessPos(r, c)
            if b.colour(s) == (game.WHITE if turn else game.BLACK):
                moves[s] = b.legalFiltered(s)
    return {
        'board': [row[:] for row in b.board], 'state': dict(b.state), 'moves': moves,
        'check': (b.inCheck(True), b.inCheck(False)), 'mate': b.isMate(turn), 'draw': b.isDraw(turn),
        'key': b.positionKey(), 'text': b.moveText(),
    }


def test_backends_agree_over_random_games():
    rng = random.Random(2024)
    positions = 0
    for _ in range(10):
        with backend('python'):
            py = Board()
        with backend('native'):
            cpp = Board()
        for _ply in range(120):
            with backend('python'):
                expected = snapshot(py)
            with backend('native'):
                got = snapshot(cpp)
            assert got == expected, f"backends differ after: {py.moveText()}"
            positions += 1
            with backend('python'):
                moves = py.legalMoves()
            if not moves or expected['mate'] or expected['draw']:
                break
            start, end = rng.choice(moves)
            promo = rng.choice('QRBN')
            with backend('python'):
                assert py.move(start, end, promotion=promo)
            with backend('native'):
                assert cpp.move(start, end, promotion=promo)
        # undo everything on both and compare once more
        with backend('python'):
            while py.back():
                pass
        with backend('native'):
            while cpp.back():
                pass
        assert cpp.board == py.board and cpp.state == py.state
    assert positions > 500


def test_engine_declines_positions_it_cannot_load():
    """Hand-made positions without kings still work: the Python rules answer."""
    with backend('native'):
        b = Board()
        b.board = [['0'] * 8 for _ in range(8)]
        b.setValue('d4', 'R')
        assert b._engine() is None
        assert 'd8' in b.legalFiltered('d4')[0]
        assert b.move('d4', 'd8')


def test_fen_text():
    b = Board()
    assert b.toFEN() == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    b.move('e2', 'e4')
    assert b.toFEN() == "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"


def test_engine_makes_the_real_moves(monkeypatch):
    with backend('native'):
        b = Board()
        calls = []
        real = Board._applyPython
        # (move notation tries moves on throwaway copies with the Python rules: those don't count)
        monkeypatch.setattr(Board, '_applyPython',
                            lambda self, *a: (calls.append(a) if self.recording else None, real(self, *a)))
        for s, e in [('e2', 'e4'), ('e7', 'e5'), ('g1', 'f3'), ('b8', 'c6'), ('f1', 'c4'), ('f8', 'c5')]:
            assert b.move(s, e)
        assert b.move('e1', 'g1') and b.name('f1') == 'R' and b.name('g1') == 'K'  # castled by the engine
        assert calls == []  # on the real board, the Python rules never had to step in


# ── The C++ evaluation is the Python one ──────────────────────────────

def test_evaluation_matches_python_exactly():
    rng = random.Random(7)
    checked = 0
    with backend('python'):
        for _ in range(15):
            b = Board()
            for _ply in range(rng.randrange(4, 90)):
                moves = b.legalMoves()
                if not moves:
                    break
                b.move(*rng.choice(moves), promotion=rng.choice('QRBN'))
                g = engine_native.Game()
                if g.set_fen(b.toFEN()):
                    assert g.evaluate() == ai._fast_evaluate(b), b.toFEN()
                    checked += 1
    assert checked > 400


@pytest.mark.parametrize("fen", [
    "4k3/8/8/8/8/8/8/4K3 w - - 0 1",            # bare kings
    "4k3/8/8/8/8/8/8/1N2K3 w - - 0 1",          # king and knight: can't mate
    "4k3/8/8/8/5b2/8/8/2B1K3 w - - 0 1",        # same-coloured bishops
    "4k3/8/8/8/8/8/8/R3K3 w - - 0 1",           # a rook is enough
    "4k3/pp6/8/8/8/8/PP6/4K3 w - - 0 1",        # pawn endgame (king tables switch)
    "6k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1",
])
def test_evaluation_special_cases(fen):
    with backend('python'):
        b = Board()
        rows = fen.split()[0].split('/')
        b.board = [[c for cell in row for c in (['0'] * int(cell) if cell.isdigit() else [cell])] for row in rows]
        assert engine_native.Game(fen).evaluate() == ai._fast_evaluate(b)


# ── The C++ search ────────────────────────────────────────────────────

def search(fen, **limits):
    return engine_native.Game(fen).search(**limits)


def test_finds_mate_in_one():
    r = search("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", max_depth=3)
    assert (name(r.start), name(r.end)) == ('a1', 'a8') and r.score > engine_native.MATE_SCORE


def test_finds_mate_in_two():
    # 1. Qxf7+? no: the classic two-rook ladder. 1. Ra7 (any) 2. Rb8#
    r = search("7k/8/8/8/8/8/R7/1R4K1 w - - 0 1", max_depth=5)
    assert r.score > engine_native.MATE_SCORE
    g = engine_native.Game("7k/8/8/8/8/8/R7/1R4K1 w - - 0 1")
    assert g.move(r.start, r.end)
    reply = g.search(max_depth=4)
    assert g.move(reply.start, reply.end)
    final = g.search(max_depth=3)
    assert g.move(final.start, final.end) and g.result() == engine_native.WHITE_WINS


def test_black_to_move_scores_are_from_whites_side():
    r = search("r3k3/8/8/8/8/8/5PPP/6K1 b - - 0 1", max_depth=3)
    assert (name(r.start), name(r.end)) == ('a8', 'a1') and r.score < -engine_native.MATE_SCORE


def test_takes_a_hanging_queen_but_not_a_defended_pawn():
    r = search("4k3/8/3q4/8/8/8/8/3QK3 w - - 0 1", max_depth=2)
    assert (name(r.start), name(r.end)) == ('d1', 'd6')
    r = search("4k3/2p5/3p4/8/8/8/8/3QK3 w - - 0 1", max_depth=1)
    assert (name(r.start), name(r.end)) != ('d1', 'd6')


def test_game_over_positions():
    mated = search("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3", max_depth=3)
    assert not mated.found and mated.score < -engine_native.MATE_SCORE
    stalemate = search("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", max_depth=3)
    assert not stalemate.found and stalemate.score == 0


def test_depth_limit_and_node_counts():
    shallow = search("r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 7", max_depth=2)
    deeper = search("r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 7", max_depth=4)
    assert shallow.depth == 2 and deeper.depth == 4 and deeper.nodes > shallow.nodes > 0


def test_time_limit_is_respected():
    started = time.perf_counter()
    r = search("r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 7", time_ms=200)
    assert r.found and r.depth >= 2
    assert time.perf_counter() - started < 1.0


def test_stop_from_another_thread():
    g = engine_native.Game("r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 7")
    threading.Timer(0.15, g.stop).start()
    started = time.perf_counter()
    r = g.search(max_depth=64)       # would run for a very long time
    assert time.perf_counter() - started < 2.0 and r.found


def test_same_seed_same_move_and_ties_vary():
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert len({(r.start, r.end) for r in (search(fen, max_depth=3, seed=5, tie_margin=30) for _ in range(4))}) == 1
    picks = {(r.start, r.end) for r in (search(fen, max_depth=3, seed=s, tie_margin=30) for s in range(30))}
    assert len(picks) > 1
    assert search(fen, max_depth=3, tie_margin=30).equal_moves > 1


def test_random_ties_never_give_up_a_mate():
    fen = "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"
    for seed in range(10):
        r = search(fen, max_depth=3, seed=seed, tie_margin=500)
        assert (name(r.start), name(r.end)) == ('a1', 'a8')


def test_search_avoids_repeating_when_winning():
    """A queen up, the engine must not walk back into a position already played."""
    g = engine_native.Game("6k1/8/8/8/8/8/5Q2/6K1 w - - 0 1")
    for s, e in [('f2', 'f3'), ('g8', 'h8'), ('f3', 'f2'), ('h8', 'g8')]:
        assert g.move(sq(s), sq(e))
    r = g.search(max_depth=4)
    assert r.score > 500
    assert (name(r.start), name(r.end)) != ('f2', 'f3')  # that would repeat the earlier position


# ── ai.py and review.py on the engine ─────────────────────────────────

def test_best_move_uses_the_engine_and_reports_promotion():
    with backend('native'):
        b = Board()
        b.board = [['0'] * 8 for _ in range(8)]
        for square, piece in {'b7': 'P', 'e1': 'K', 'h8': 'k'}.items():
            b.setValue(square, piece)
        for flag in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
            b.state[flag] = False
        move = ai.best_move(b, depth=2)
        assert isinstance(move, ai.AIMove) and tuple(move) == ('b7', 'b8') and move.promotion == 'Q'
        start, end = move  # still unpacks as a plain pair


def test_best_move_knows_the_game_history():
    with backend('native'):
        b = Board()
        for s, e in [('g1', 'f3'), ('g8', 'f6'), ('f3', 'g1'), ('f6', 'g8')]:
            b.move(s, e)
        g = ai.native_game(b)
        assert g is not None and len(b.moveLog) == 4
        assert g.revert()  # it replayed the moves, so it can take one back
        # A copy has no move list of its own; passing the moves keeps the history
        moves = [(s, e, p) for s, e, _, p in b.moveLog]
        assert ai.native_game(b.copy(), moves).revert()
        assert not ai.native_game(b.copy()).revert()


def test_levels_are_ordered():
    easy, medium, hard = (ai.NATIVE_LEVELS[i] for i in (1, 2, 3))
    assert easy['max_depth'] < medium['max_depth'] < hard['max_depth']
    assert hard.get('time_ms', 0) > 0
    # The dial: each level searches at least as deep / long as the one before,
    # and is at most as random
    assert sorted(ai.LEVELS) == list(range(1, 11))
    effort = [(lv['native'].get('time_ms', 0), lv['native']['max_depth']) for lv in map(ai.LEVELS.get, range(1, 11))]
    assert effort == sorted(effort)
    margins = [ai.LEVELS[i]['native']['tie_margin'] for i in range(1, 11)]
    assert margins == sorted(margins, reverse=True)
    assert [ai.LEVELS[i]['python'] for i in range(1, 11)] == [1, 1, 1, 2, 2, 2, 3, 3, 3, 3]


def test_best_move_at_every_dial_level():
    with backend('native'):
        b = Board()
        b.move('e2', 'e4')
        for level in (1, 2, 3, 4, 5, 6):       # the timed levels above 6 are the same code path
            move = ai.best_move(b, level=level)
            assert b.isLegal(*move), (level, move)
    with backend('python'):
        b = Board()
        assert ai.best_move(b, level=1) is not None


def test_python_ai_is_used_when_the_engine_is_off():
    with backend('python'):
        b = Board()
        assert ai.native_game(b) is None
        move = ai.best_move(b, depth=1)
        assert move is not None and not isinstance(move, ai.AIMove)


def test_review_with_the_engine_finds_the_blunder():
    import review
    with backend('native'):
        assert review.default_depth() == review.NATIVE_REVIEW_DEPTH
        moves = [(m[:2], m[2:], 'Q') for m in ['e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6', 'h5f7']]
        rv = review.review_moves(moves)
        assert [r.label for r in rv][5] == 'Blunder' and rv[6].label == 'Best'
        assert rv[6].san == 'Qxf7#'
