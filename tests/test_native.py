"""Tests for the C++ engine itself (through its C wrapper), for the game's
Board staying in step with it, and for the AI built on its search."""
import random
import threading
import time

import pytest

import ai
import game
from game import Board

engine_native = game.engine

sq = engine_native.square_index
name = engine_native.square_name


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


# ── The game's Board stays in step with the engine ───────────────────

def test_board_follows_the_engine_over_random_games():
    """Board keeps its own copy of the squares, turn and castling rights for
    drawing, undo and notation. Play random games and check it against an
    engine game that is simply given the same moves."""
    rng = random.Random(2024)
    positions = 0
    start = Board()
    for _ in range(10):
        b = Board()
        g = engine_native.Game()
        for _ply in range(120):
            cells = ''.join(' ' if c in ('0', 'X') else c for row in b.board for c in row)
            assert cells == g.board(), b.moveText()
            assert b.state["whiteTurn"] == g.white_to_move()
            assert b.toFEN().split()[:3] == g.fen().split()[:3], b.moveText()   # incl. castling rights
            moves = b.legalMoves()
            assert sorted(moves) == sorted((name(s), name(e)) for s, e in g.legal_all())
            turn = b.state["whiteTurn"]
            assert b.inCheck(turn) == g.in_check(turn)
            assert b.isMate(turn) == (g.result() in (engine_native.WHITE_WINS, engine_native.BLACK_WINS))
            positions += 1
            if not moves or b.isDraw(turn):
                assert g.result() != engine_native.IN_PROGRESS
                break
            s, e = rng.choice(moves)
            promo = rng.choice('QRBN')
            assert b.move(s, e, promotion=promo) and g.move(sq(s), sq(e), promo)
        while b.back():   # undo everything
            pass
        assert b.board == start.board and b.state == start.state
    assert positions > 500


def test_positions_the_engine_cannot_load_have_no_moves():
    b = Board()
    b.board = [['0'] * 8 for _ in range(8)]
    b.setValue('d4', 'R')   # no kings
    assert b._engine() is None
    assert b.legalFiltered('d4') == ([], []) and not b.move('d4', 'd8')
    assert b.name('d4') == 'R'


def test_fen_text():
    b = Board()
    assert b.toFEN() == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    b.move('e2', 'e4')
    assert b.toFEN() == "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"


def test_moves_come_from_the_engine():
    b = Board()
    for s, e in [('e2', 'e4'), ('e7', 'e5'), ('g1', 'f3'), ('b8', 'c6'), ('f1', 'c4'), ('f8', 'c5')]:
        assert b.move(s, e)
    assert b.move('e1', 'g1') and b.name('f1') == 'R' and b.name('g1') == 'K'  # castled
    assert not b.state["whiteCastle"] and not b.state["whiteCastleLong"]
    # test=False doesn't let an illegal move through on a copy either
    c = b.copy()
    assert not c.move('e8', 'e1', False) and c.board == b.board


# ── The evaluation ────────────────────────────────────────────────────

def mirrored(fen: str) -> str:
    """The same position with the colours swapped (and the board turned over)."""
    rows, turn, castling, ep = fen.split()[:4]
    rows = '/'.join(row.swapcase() for row in reversed(rows.split('/')))
    castling = ''.join(sorted(castling.swapcase())) if castling != '-' else '-'
    if ep != '-':
        ep = ep[0] + str(9 - int(ep[1]))
    return f"{rows} {'b' if turn == 'w' else 'w'} {castling} {ep} 0 1"


def test_evaluation_is_the_same_for_both_colours():
    rng = random.Random(7)
    checked = 0
    for _ in range(15):
        b = Board()
        for _ply in range(rng.randrange(4, 90)):
            moves = b.legalMoves()
            if not moves:
                break
            b.move(*rng.choice(moves), promotion=rng.choice('QRBN'))
            fen = b.toFEN()
            assert engine_native.Game(fen).evaluate() == -engine_native.Game(mirrored(fen)).evaluate(), fen
            checked += 1
    assert checked > 400


@pytest.mark.parametrize("fen, verdict", [
    ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", 'level'),            # bare kings
    ("4k3/8/8/8/8/8/8/1N2K3 w - - 0 1", 'level'),          # king and knight: can't mate
    ("4k3/8/8/8/5b2/8/8/2B1K3 w - - 0 1", 'level'),        # same-coloured bishops
    ("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", 'white'),           # a rook is enough
    ("4k3/pp6/8/8/8/8/PP6/4K3 w - - 0 1", 'level'),        # symmetrical pawn endgames
    ("6k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1", 'level'),
    ("rnb1kbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 'white'),   # a queen up
])
def test_evaluation_special_cases(fen, verdict):
    score = engine_native.Game(fen).evaluate()
    assert (score == 0) if verdict == 'level' else (score > 400)


# ── The search ────────────────────────────────────────────────────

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

def test_best_move_reports_promotion():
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
    b = Board()
    for s, e in [('g1', 'f3'), ('g8', 'f6'), ('f3', 'g1'), ('f6', 'g8')]:
        b.move(s, e)
    g = ai.engine_game(b)
    assert g is not None and len(b.moveLog) == 4
    assert g.revert()  # it replayed the moves, so it can take one back
    # A copy has no move list of its own; passing the moves keeps the history
    moves = [(s, e, p) for s, e, _, p in b.moveLog]
    assert ai.engine_game(b.copy(), moves).revert()
    assert not ai.engine_game(b.copy()).revert()


def test_levels_are_ordered():
    # The dial: six levels, each allowed to look at more than the one before
    # (the last thinks by time), at most as random, and rated higher
    assert sorted(ai.LEVELS) == [1, 2, 3, 4, 5, 6] and ai.MAX_LEVEL == 6
    limits = [ai.level_limits(i) for i in range(1, 7)]
    nodes = [lv.get('max_nodes', 0) for lv in limits[:5]]
    assert nodes == sorted(nodes) and nodes[0] > 0
    assert limits[5].get('time_ms', 0) > 0 and 'max_nodes' not in limits[5]
    margins = [lv['tie_margin'] for lv in limits]
    assert margins == sorted(margins, reverse=True)
    elos = [ai.level_elo(i) for i in range(1, 7)]
    assert elos == sorted(elos) and elos[0] == 800 and elos[-1] == 1950
    assert all(150 <= b - a <= 350 for a, b in zip(elos, elos[1:]))   # evenly spaced, roughly
    assert [ai.LEVELS[i]['tier'] for i in range(1, 7)] == [1, 1, 2, 2, 3, 3]
    assert [ai.level_name(i) for i in (1, 6)] == ['Beginner', 'Expert']
    assert ai.LEVEL_FOR_DEPTH == {1: 2, 2: 4, 3: 6}


def test_ten_level_saves_map_onto_the_six_levels():
    # weaker old levels to the beginner ones, the old timed levels to the top
    assert set(ai.LEVEL_FROM_TEN) == set(range(1, 11)) and set(ai.LEVEL_FROM_TEN.values()) <= set(ai.LEVELS)
    mapped = [ai.LEVEL_FROM_TEN[i] for i in range(1, 11)]
    assert mapped == sorted(mapped) and mapped[0] == 1 and mapped[-1] == 6


def test_a_level_looks_at_no_more_positions_than_it_is_allowed():
    b = Board()
    b.move('a2', 'a3')   # out of the opening book
    for level in (1, 3, 5):
        allowed = ai.level_limits(level)['max_nodes']
        found = ai.engine_game(b).search(max_nodes=allowed)
        assert found.found and 0 < found.nodes <= allowed * 1.2 + 200, (level, found.nodes)


def test_best_move_at_every_dial_level():
    b = Board()
    b.move('e2', 'e4')
    for level in (1, 2, 3, 4, 5):          # (level 6 thinks for a second)
        move = ai.best_move(b, level=level)
        assert b.isLegal(*move), (level, move)


def test_accepts_draw_when_worse_but_not_when_winning():
    def position(pieces, white_to_move=True):
        b = Board()
        b.board = [['0'] * 8 for _ in range(8)]
        for square, piece in pieces.items():
            b.setValue(square, piece)
        for flag in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
            b.state[flag] = False
        b.state["whiteTurn"] = white_to_move
        return b
    queen_up = position({'g1': 'K', 'a8': 'k', 'd4': 'Q', 'h2': 'P'})
    assert not ai.accepts_draw(queen_up, ai_is_white=True)
    assert ai.accepts_draw(queen_up, ai_is_white=False)
    assert not ai.accepts_draw(Board(), ai_is_white=True)   # level, but the game has only begun


def test_review_finds_the_blunder():
    import review
    moves = [(m[:2], m[2:], 'Q') for m in ['e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6', 'h5f7']]
    rv = review.review_moves(moves)
    assert [r.label for r in rv][5] == 'Blunder' and rv[6].label == 'Best'
    assert rv[6].san == 'Qxf7#'


# ── The opening book ──────────────────────────────────────────────────

def played(*moves):
    b = Board()
    for m in moves:
        assert b.move(m[:2], m[2:]), m
    return b


def test_book_file_is_legal_and_up_to_date():
    """openings.txt is the book people edit; book_data.h is what the engine
    reads. Every line must be legal and the two must match."""
    import make_book
    lines = make_book.read_lines()        # exits with the line number if a move is illegal
    with open(make_book.OUT, encoding='utf-8') as f:
        assert f.read() == make_book.render(lines), "run: python make_book.py"
    assert len(lines) > 80 and len({name for name, _ in lines}) == len(lines)   # no name twice
    assert engine_native.load().ce_book_lines() == len(lines)   # the engine accepted every line


def test_openings_are_named():
    assert ai.opening_name(Board()) == ''
    assert ai.opening_name(played('e2e4', 'c7c5')) == 'Sicilian Defence'
    assert ai.opening_name(played('e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5')) == 'Ruy Lopez'
    # The name sticks once the game leaves the book...
    assert ai.opening_name(played('e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5', 'h7h5')) == 'Ruy Lopez'
    # ...and a position is recognised whatever order the moves came in
    assert ai.opening_name(played('g1f3', 'd7d5', 'd2d4', 'g8f6', 'c1f4', 'e7e6', 'e2e3', 'f8d6',
                                  'f4g3', 'e8g8')) == 'London System, with Nf3'
    assert ai.opening_name(played('a2a3', 'h7h6')) == ''


def test_book_moves_are_instant_and_legal():
    b = played('e2e4', 'e7e5', 'g1f3')
    g = ai.engine_game(b)
    found = g.search(max_depth=30, use_book=True, seed=3)
    assert found.found and found.depth == 0 and found.nodes == 0
    assert b.isLegal(name(found.start), name(found.end))
    # Different seeds choose different book moves; the same seed the same one
    choices = {(g.search(use_book=True, seed=s).start, g.search(use_book=True, seed=s).end) for s in range(12)}
    assert len(choices) == found.equal_moves >= 3          # Nc6, Nf6, d6
    # Without use_book, and out of the book, it searches
    assert g.search(max_depth=2).depth == 2
    assert ai.engine_game(played('a2a3', 'h7h6')).search(max_depth=2, use_book=True).depth == 2


def test_levels_from_three_up_know_openings():
    assert [bool(ai.LEVELS[i]['limits'].get('use_book')) for i in range(1, 7)] == [False, False] + [True] * 4
    # A long main line: the AI follows the book all the way when both sides do
    b = Board()
    for _ in range(8):
        move = ai.best_move(b, level=6)     # would take 1 second each if it searched
        b.move(move[0], move[1], promotion=move.promotion)
    assert ai.opening_name(b) != '' and len(b.moveLog) == 8


def test_review_does_not_use_the_book():
    assert ai.analyse(Board(), 2)[1] is not None and ai.engine_game(Board()).search(max_depth=2).depth == 2
