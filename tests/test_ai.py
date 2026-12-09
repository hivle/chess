import time
from game import Board
from ai import evaluate, best_move, analyse


def setup_board(pieces: dict[str, str]) -> Board:
    b = Board()
    b.board = [['0'] * 8 for _ in range(8)]
    for sq, piece in pieces.items():
        b.setValue(sq, piece)
    return b


def play_moves(moves: list[str]) -> Board:
    b = Board()
    for m in moves:
        assert b.move(m[:2], m[2:]), f"Move {m} failed"
    return b


# ── Evaluation Tests ─────────────────────────────────────────────────────

class TestEvaluation:
    def test_initial_position_balanced(self):
        b = Board()
        score = evaluate(b)
        assert score == 0, f"Initial position should be 0, got {score}"

    def test_white_material_advantage(self):
        b = setup_board({
            'e1': 'K', 'e8': 'k',
            'd4': 'Q',  # white has extra queen
        })
        score = evaluate(b)
        assert score > 0, f"White should be ahead with extra queen, got {score}"

    def test_black_material_advantage(self):
        b = setup_board({
            'e1': 'K', 'e8': 'k',
            'd4': 'q',  # black has extra queen
        })
        score = evaluate(b)
        assert score < 0, f"Black should be ahead with extra queen, got {score}"

    def test_checkmate_white_wins(self):
        b = play_moves(['e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6', 'h5f7'])
        score, move = analyse(b, 1)
        assert score > 90000 and move is None, f"Scholar's mate should be huge positive, got {score}"

    def test_checkmate_black_wins(self):
        b = play_moves(['f2f3', 'e7e5', 'g2g4', 'd8h4'])
        score, move = analyse(b, 1)
        assert score < -90000 and move is None, f"Fool's mate should be huge negative, got {score}"

    def test_mate_in_one_is_seen(self):
        b = play_moves(['e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6'])
        score, move = analyse(b, 2)
        assert score > 90000 and move == ('h5', 'f7')

    def test_center_bonus(self):
        # (plus a pawn, since K+N v K is a dead draw and scores 0 either way)
        b1 = setup_board({'e1': 'K', 'e8': 'k', 'a1': 'N', 'h2': 'P'})
        b2 = setup_board({'e1': 'K', 'e8': 'k', 'e4': 'N', 'h2': 'P'})
        assert evaluate(b2) > evaluate(b1), "Knight in center should score higher"


# ── Move Generation Tests ────────────────────────────────────────────────

class TestMoveGeneration:
    def test_initial_white_moves(self):
        # 16 pawn moves (8 single + 8 double) + 4 knight moves
        assert len(Board().legalMoves()) == 20

    def test_initial_black_moves(self):
        assert len(play_moves(['e2e4']).legalMoves()) == 20

    def test_no_moves_in_mate(self):
        b = play_moves(['f2f3', 'e7e5', 'g2g4', 'd8h4'])
        assert b.legalMoves() == []


# ── Best Move Tests ──────────────────────────────────────────────────────

class TestBestMove:
    def test_captures_hanging_queen(self):
        """AI should capture a free queen."""
        b = setup_board({
            'e1': 'K', 'e8': 'k',
            'd4': 'N', 'e6': 'q',  # knight can take queen
        })
        move = best_move(b, depth=2)
        assert move == ('d4', 'e6'), f"Should capture queen, got {move}"

    def test_avoids_losing_queen(self):
        """AI should not move queen to a square defended by a rook."""
        b = setup_board({
            'e1': 'K', 'e8': 'k',
            'd1': 'Q', 'a4': 'r', 'h4': 'r',  # rooks defend rank 4
        })
        move = best_move(b, depth=3)
        if move:
            start, end = move
            # Queen should not go to rank 4 (defended by rooks)
            if start == 'd1':
                assert end[1] != '4', f"Should not move queen to defended rank 4, got {move}"

    def test_finds_mate_in_one(self):
        """AI should find checkmate in one move."""
        b = setup_board({
            'e1': 'K', 'h8': 'k', 'f7': 'p', 'g7': 'p', 'h7': 'p',
            'a1': 'R',
        })
        # Disable castling so AI doesn't prefer castle over mate
        b.state["whiteCastle"] = False
        b.state["whiteCastleLong"] = False
        b.state["blackCastle"] = False
        b.state["blackCastleLong"] = False
        move = best_move(b, depth=3)
        assert move == ('a1', 'a8'), f"Should find back-rank mate Ra8#, got {move}"

    def test_returns_none_when_no_moves(self):
        """A checkmated side has no legal move, so best_move returns None."""
        b = play_moves(['f2f3', 'e7e5', 'g2g4', 'd8h4'])
        assert best_move(b, depth=1) is None

    def test_black_captures_queen(self):
        """AI playing black should capture a hanging queen."""
        b = setup_board({
            'e1': 'K', 'e8': 'k',
            'd5': 'Q', 'c3': 'n',  # black knight on c3 can take queen on d5
        })
        b.state["whiteTurn"] = False
        move = best_move(b, depth=2)
        assert move[1] == 'd5', f"Should capture queen on d5, got {move}"

    def test_depth_1_is_fast(self):
        b = Board()
        start = time.perf_counter()
        move = best_move(b, depth=1)
        elapsed = time.perf_counter() - start
        assert move is not None
        assert elapsed < 2.0, f"Depth 1 too slow: {elapsed:.2f}s"

    def test_depth_2_is_reasonable(self):
        b = Board()
        start = time.perf_counter()
        move = best_move(b, depth=2)
        elapsed = time.perf_counter() - start
        assert move is not None
        assert elapsed < 10.0, f"Depth 2 too slow: {elapsed:.2f}s"


# ── Search Tests ─────────────────────────────────────────────────────────

class TestSearch:
    def test_white_finds_a_move(self):
        b = setup_board({'e1': 'K', 'e8': 'k', 'a2': 'P'})
        score, move = analyse(b, 1)
        assert move is not None and score > 0

    def test_black_finds_a_move(self):
        b = setup_board({'e1': 'K', 'e8': 'k', 'a7': 'p'})
        b.state["whiteTurn"] = False
        score, move = analyse(b, 1)
        assert move is not None and score < 0

    def test_same_search_same_answer(self):
        b = setup_board({'e1': 'K', 'e8': 'k', 'd4': 'N', 'e6': 'q'})
        assert analyse(b, 3) == analyse(b, 3)

    def test_position_without_kings_has_no_answer(self):
        b = setup_board({'d4': 'N', 'e6': 'q'})
        assert analyse(b, 2) == (0, None)
        assert best_move(b) is None
        assert evaluate(b) == 0


# ── AI Game Simulation Tests ─────────────────────────────────────────────

class TestAIGameSimulation:
    def test_ai_vs_ai_10_moves(self):
        """Two AIs play 10 moves without crashing."""
        b = Board()
        for i in range(10):
            move = best_move(b, depth=1)
            if move is None:
                break
            assert b.move(move[0], move[1]), f"AI move {i} failed: {move}"

    def test_ai_vs_ai_until_end(self):
        """Two AIs play until game ends (max 100 moves to prevent infinite games)."""
        b = Board()
        for i in range(100):
            if b.isMate(b.state["whiteTurn"]) or b.isDraw(b.state["whiteTurn"]):
                break
            move = best_move(b, depth=1)
            if move is None:
                break
            b.move(move[0], move[1])
        # Just verify it didn't crash

    def test_ai_game_speed(self):
        """Benchmark: AI vs AI game at depth 1."""
        b = Board()
        start = time.perf_counter()
        for i in range(20):
            move = best_move(b, depth=1)
            if move is None:
                break
            b.move(move[0], move[1])
        elapsed = time.perf_counter() - start
        print(f"\n  AI vs AI 20 moves (depth=1): {elapsed:.2f}s")
        assert elapsed < 30.0, f"AI game too slow: {elapsed:.1f}s"


class TestQuiescence:
    def _defended_pawn(self):
        b = setup_board({'e1': 'K', 'e8': 'k', 'd1': 'Q', 'd6': 'p', 'c7': 'p'})
        for k in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
            b.state[k] = False
        return b

    def test_easy_ai_wont_trade_queen_for_pawn(self):
        # Qxd6 looks like +1 pawn at depth 1, but c7xd6 wins the queen back
        for _ in range(5):
            assert best_move(self._defended_pawn(), depth=1) != ('d1', 'd6')

    def test_still_takes_undefended_piece(self):
        b = setup_board({'e1': 'K', 'e8': 'k', 'd1': 'Q', 'd6': 'r'})
        for k in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
            b.state[k] = False
        assert best_move(b, depth=1) == ('d1', 'd6')

    def test_dead_draw_scores_zero(self):
        assert evaluate(setup_board({'e1': 'K', 'e8': 'k', 'b1': 'N'})) == 0


class TestVariety:
    def test_random_ties_give_different_openings(self):
        assert len({best_move(Board(), depth=2) for _ in range(12)}) > 1

    def test_randomize_off_is_deterministic(self):
        assert len({best_move(Board(), depth=2, randomize=False) for _ in range(4)}) == 1


class TestDrawAwareness:
    def _winning(self):
        # White is a queen up; shuffling back to an old position would throw it away
        b = setup_board({'g1': 'K', 'a8': 'k', 'd4': 'Q', 'h2': 'P'})
        for k in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
            b.state[k] = False
        b.positions = [b.positionKey()]
        return b

    def test_winning_side_avoids_repetition(self):
        b = self._winning()
        start = b.positionKey()
        for _ in range(6):
            mv = best_move(b, depth=2)
            b.move(*mv)
            assert not b.gameDraw, f"AI walked into a repetition: {b.moveText()}"

    def test_fifty_move_limit_is_draw_for_search(self):
        b = self._winning()
        b.state["repeatedMoves"] = 99   # next quiet move ends the game as a draw
        b.board[6][7] = '0'              # no pawn moves to reset the counter
        score, _ = analyse(b, 1)
        assert score == 0  # every move hits the 50-move draw


class TestEvaluationTerms:
    def test_initial_position_symmetric(self):
        assert evaluate(Board()) == 0

    def test_doubled_pawns_penalised(self):
        good = setup_board({'e1': 'K', 'e8': 'k', 'd2': 'P', 'e2': 'P', 'd7': 'p', 'e7': 'p'})
        bad = setup_board({'e1': 'K', 'e8': 'k', 'd2': 'P', 'd3': 'P', 'd7': 'p', 'e7': 'p'})
        assert evaluate(bad) < evaluate(good)

    def test_passed_pawn_rewarded(self):
        # White pawn on a5; an enemy pawn on b7 can still stop it, one on f7 can't
        blocked = setup_board({'e1': 'K', 'e8': 'k', 'a5': 'P', 'b7': 'p'})
        passed = setup_board({'e1': 'K', 'e8': 'k', 'a5': 'P', 'f7': 'p'})
        assert evaluate(passed) > evaluate(blocked)

    def test_passed_pawn_bonus_grows_as_it_advances(self):
        near = setup_board({'e1': 'K', 'e8': 'k', 'a7': 'P', 'h7': 'p'})
        far = setup_board({'e1': 'K', 'e8': 'k', 'a4': 'P', 'h7': 'p'})
        assert evaluate(near) > evaluate(far)
        near = setup_board({'e1': 'K', 'e8': 'k', 'a2': 'p', 'h2': 'P'})
        far = setup_board({'e1': 'K', 'e8': 'k', 'a5': 'p', 'h2': 'P'})
        assert evaluate(near) < evaluate(far)
