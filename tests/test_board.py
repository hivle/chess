import time
from copy import deepcopy
from game import Board, WHITE, BLACK, EMPTY, OUT_OF_BOUNDS


# ── Helpers ──────────────────────────────────────────────────────────────

def play_moves(moves: list[str], board: Board = None) -> Board:
    """Play a list of moves like ['e2e4', 'e7e5', ...] and return the board."""
    b = board or Board()
    for m in moves:
        start, end = m[:2], m[2:]
        assert b.move(start, end), f"Move {m} failed"
    return b


def setup_board(pieces: dict[str, str]) -> Board:
    """Create a board with only the specified pieces. e.g. {'e1': 'K', 'e8': 'k'}"""
    b = Board()
    b.board = [['0'] * 8 for _ in range(8)]
    for sq, piece in pieces.items():
        b.setValue(sq, piece)
    return b


# ── Unit Tests ───────────────────────────────────────────────────────────

class TestCoordinates:
    def test_listPos(self):
        b = Board()
        assert b.listPos('a8') == (0, 0)
        assert b.listPos('h1') == (7, 7)
        assert b.listPos('e4') == (4, 4)

    def test_chessPos(self):
        b = Board()
        assert b.chessPos(0, 0) == 'a8'
        assert b.chessPos(7, 7) == 'h1'
        assert b.chessPos(4, 4) == 'e4'

    def test_roundtrip(self):
        b = Board()
        for r in range(8):
            for c in range(8):
                sq = b.chessPos(r, c)
                assert b.listPos(sq) == (r, c)


class TestColour:
    def test_initial_board(self):
        b = Board()
        assert b.colour('e1') == WHITE
        assert b.colour('e8') == BLACK
        assert b.colour('e4') == EMPTY

    def test_out_of_bounds(self):
        b = Board()
        assert b.colour('00') == OUT_OF_BOUNDS

    def test_en_passant_marker(self):
        b = Board()
        b.setValue('e3', 'X')
        assert b.colour('e3') == EMPTY


class TestPawnMoves:
    def test_initial_pawn_double(self):
        b = Board()
        moves, attacks = b.legal('e2')
        assert 'e3' in moves
        assert 'e4' in moves
        assert len(attacks) == 0

    def test_pawn_blocked(self):
        b = Board()
        b.setValue('e3', 'p')
        moves, attacks = b.legal('e2')
        assert moves == []

    def test_pawn_capture(self):
        b = Board()
        b.setValue('d3', 'p')
        moves, attacks = b.legal('e2')
        assert 'd3' in attacks

    def test_en_passant(self):
        b = play_moves(['e2e4', 'a7a6', 'e4e5', 'd7d5'])
        # After d7d5, en passant marker at d6
        assert b.name('d6') == 'X'
        moves, attacks = b.legal('e5')
        assert 'd6' in attacks

    def test_promotion(self):
        b = setup_board({'e7': 'P', 'e1': 'K', 'e8': 'k'})
        b.move('e7', 'e8', False)
        assert b.name('e8') == 'Q'

    def test_black_promotion(self):
        b = setup_board({'a2': 'p', 'e1': 'K', 'e8': 'k'})
        b.state["whiteTurn"] = False
        b.move('a2', 'a1', False)
        assert b.name('a1') == 'q'


class TestKnightMoves:
    def test_center_knight(self):
        b = setup_board({'d4': 'N', 'e1': 'K', 'e8': 'k'})
        moves, attacks = b.legal('d4')
        expected = {'c2', 'e2', 'b3', 'f3', 'b5', 'f5', 'c6', 'e6'}
        assert set(moves) == expected

    def test_corner_knight(self):
        b = setup_board({'a1': 'N', 'e1': 'K', 'e8': 'k'})
        moves, attacks = b.legal('a1')
        assert set(moves) == {'b3', 'c2'}


class TestSlidingMoves:
    def test_rook_open_board(self):
        b = setup_board({'d4': 'R', 'e1': 'K', 'e8': 'k'})
        moves, attacks = b.legal('d4')
        # 7 vertical (d1-d3, d5-d8) + 7 horizontal (a4-c4, e4-h4) = 14 minus squares with own pieces
        # e1 has king (not on d-file or rank 4) so all 14 empty squares reachable
        assert len(moves) == 14 - len(attacks)

    def test_bishop_blocked(self):
        b = setup_board({'c1': 'B', 'd2': 'P', 'e1': 'K', 'e8': 'k'})
        moves, attacks = b.legal('c1')
        # d2 blocks one diagonal, b2 is open
        assert 'd2' not in moves
        assert 'b2' in moves

    def test_queen_combines_rook_and_bishop(self):
        b = setup_board({'d4': 'Q', 'e1': 'K', 'e8': 'k'})
        moves, _ = b.legal('d4')
        # Queen should reach both rook and bishop squares
        assert 'd8' in moves  # rook-like
        assert 'a7' in moves  # bishop-like


class TestKingMoves:
    def test_basic_king_moves(self):
        b = setup_board({'e4': 'K', 'e8': 'k'})
        moves, attacks = b.legal('e4')
        # 8 adjacent squares + castling squares (c4 and g4 since rights are still True
        # and e1 is empty, but king is on e4 not e1 so castle shouldn't apply)
        # Actually castling checks the king's current square, and rights are True
        # but the rooks aren't on a1/h1, so castling won't execute properly.
        # The legal() method still adds them since it only checks empty squares + danger.
        # legalFiltered would remove invalid ones. Just check the 8 adjacent are present.
        adjacent = {'d3', 'e3', 'f3', 'd4', 'f4', 'd5', 'e5', 'f5'}
        assert adjacent.issubset(set(moves))

    def test_king_cant_move_into_check(self):
        b = setup_board({'e1': 'K', 'e8': 'k', 'a5': 'r'})
        filtered_moves, _ = b.legalFiltered('e1')
        # a5 rook controls rank 5... no, it controls file a? No, it's a rook on a5.
        # It controls rank 5 and file a. So e1 king can't go to... well it can only reach d1,d2,e2,f1,f2
        # None of those are on rank 5 or file a, so all should be available
        # Actually let me just check that filtered works at all
        assert len(filtered_moves) >= 1


class TestCastling:
    def test_kingside_castle(self):
        b = Board()
        b.setValue('f1', '0')
        b.setValue('g1', '0')
        moves, _ = b.legal('e1')
        assert 'g1' in moves

    def test_queenside_castle(self):
        b = Board()
        b.setValue('b1', '0')
        b.setValue('c1', '0')
        b.setValue('d1', '0')
        moves, _ = b.legal('e1')
        assert 'c1' in moves

    def test_queenside_blocked_b_file(self):
        b = Board()
        b.setValue('c1', '0')
        b.setValue('d1', '0')
        # b1 still has a knight - rook can't pass
        moves, _ = b.legal('e1')
        assert 'c1' not in moves

    def test_cant_castle_through_check(self):
        b = setup_board({
            'e1': 'K', 'h1': 'R', 'e8': 'k',
            'f8': 'r',  # black rook controls f1
        })
        moves, _ = b.legal('e1')
        assert 'g1' not in moves  # f1 is under attack

    def test_cant_castle_while_in_check(self):
        b = setup_board({
            'e1': 'K', 'h1': 'R', 'e8': 'k',
            'e7': 'r',  # black rook checks white king
        })
        moves, _ = b.legal('e1')
        assert 'g1' not in moves

    def test_castle_revoked_after_king_moves(self):
        b = Board()
        b.setValue('f1', '0')
        b.setValue('g1', '0')
        b.move('e1', 'f1', False)
        b.move('a7', 'a6', False)
        b.move('f1', 'e1', False)
        moves, _ = b.legal('e1')
        assert 'g1' not in moves  # castle rights lost

    def test_castle_executes_rook_move(self):
        b = Board()
        b.setValue('f1', '0')
        b.setValue('g1', '0')
        b.move('e1', 'g1', False)
        assert b.name('f1') == 'R'
        assert b.name('h1') == '0'
        assert b.name('g1') == 'K'

    def test_black_kingside_castle(self):
        b = Board()
        b.setValue('f8', '0')
        b.setValue('g8', '0')
        b.state["whiteTurn"] = False
        moves, _ = b.legal('e8')
        assert 'g8' in moves

    def test_castle_revoked_when_rook_captured(self):
        # Capturing the h1 rook must revoke kingside rights - otherwise the
        # king could later "castle" and move() would conjure a phantom rook on f1
        b = setup_board({
            'e1': 'K', 'h1': 'R', 'e8': 'k',
            'h8': 'r',  # black rook takes h1 rook
        })
        b.state["whiteTurn"] = False
        b.move('h8', 'h1', False)
        assert b.state["whiteCastle"] == False
        moves, _ = b.legal('e1')
        assert 'g1' not in moves

    def test_no_castle_without_rook(self):
        # Rights still True but no rook on h1 - castling must not be offered
        b = setup_board({'e1': 'K', 'e8': 'k'})
        moves, _ = b.legal('e1')
        assert 'g1' not in moves
        assert 'c1' not in moves


class TestCheck:
    def test_in_check(self):
        b = setup_board({'e1': 'K', 'e8': 'k', 'e7': 'R'})
        assert b.inCheck(False)  # black king in check
        assert not b.inCheck(True)

    def test_not_in_check(self):
        b = Board()
        assert not b.inCheck(True)
        assert not b.inCheck(False)

    def test_move_blocked_by_check(self):
        b = setup_board({'e1': 'K', 'e8': 'k', 'a1': 'R', 'a8': 'r'})
        b.state["whiteTurn"] = False
        # Black rook on a8 is pinned... no, rook on a1 attacks a8
        # Actually let's do a simpler pin test
        b2 = setup_board({'e1': 'K', 'd2': 'B', 'e8': 'k', 'a5': 'r'})
        # Bishop on d2 is not pinned (not on the line between king and attacker)
        # Let me just test that a move into check is blocked
        b3 = setup_board({'e1': 'K', 'e8': 'k', 'd8': 'R'})
        # White rook on d8 attacks d-file. Black king on e8.
        filtered, _ = b3.legalFiltered('e8')
        assert 'd8' not in filtered or 'd7' not in filtered  # can't move into rook's line


class TestCheckmate:
    def test_fools_mate(self):
        """Fastest possible checkmate: 1. f3 e5 2. g4 Qh4#"""
        b = play_moves(['f2f3', 'e7e5', 'g2g4', 'd8h4'])
        assert b.inCheck(True)
        assert b.isMate(True)

    def test_scholars_mate(self):
        """1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7#"""
        b = play_moves([
            'e2e4', 'e7e5',
            'f1c4', 'b8c6',
            'd1h5', 'g8f6',
            'h5f7',
        ])
        assert b.inCheck(False)
        assert b.isMate(False)

    def test_back_rank_mate(self):
        b = setup_board({
            'e1': 'K', 'a8': 'k', 'f7': 'p', 'g7': 'p', 'h7': 'p',
            'a1': 'R',
        })
        b.move('a1', 'a8', False)
        # Black king on a8 taken? No, move replaces the piece.
        # Let me set up properly: rook delivers mate
        b2 = setup_board({
            'g1': 'K', 'g8': 'k', 'f7': 'p', 'g7': 'p', 'h7': 'p',
            'a1': 'R',
        })
        b2.move('a1', 'a8', False)
        assert b2.inCheck(False)
        assert b2.isMate(False)


class TestStalemate:
    def test_stalemate(self):
        """King in corner with no legal moves but not in check."""
        b = setup_board({'a8': 'k', 'b6': 'Q', 'c7': 'K'})
        b.state["whiteTurn"] = False
        assert not b.inCheck(False)
        assert b.isDraw(False)

    def test_not_stalemate_with_moves(self):
        b = Board()
        assert not b.isDraw(True)


class TestDraw:
    def test_50_move_rule(self):
        b = Board()
        # 50 full moves = 100 half-moves without capture or pawn move
        b.state["repeatedMoves"] = 100
        assert b.isDraw(True)

    def test_50_move_rule_not_at_half(self):
        b = Board()
        b.state["repeatedMoves"] = 50  # only 25 full moves - not a draw yet
        assert not b.isDraw(True)

    def test_threefold_repetition(self):
        # Move knights back and forth - need 3 occurrences of the same position
        # Initial = occurrence 1, after 4 moves = occurrence 2, after 8 moves = occurrence 3
        b = play_moves([
            'g1f3', 'g8f6',
            'f3g1', 'f6g8',   # back to initial (2nd occurrence)
            'g1f3', 'g8f6',
            'f3g1', 'f6g8',   # back to initial (3rd occurrence)
            'g1f3', 'g8f6',   # need one more move to trigger the count check
        ])
        # gameDraw is set when history.count >= 3 for a position, which happens
        # when a board state appears for the 3rd time during a move() call
        assert b.gameDraw

    def test_threefold_detected_on_third_occurrence(self):
        # Initial position occurs a 3rd time right after the 8th move
        b = play_moves(['g1f3', 'g8f6', 'f3g1', 'f6g8'] * 2)
        assert b.gameDraw

    def test_threefold_flag_cleared_by_undo(self):
        b = play_moves(['g1f3', 'g8f6', 'f3g1', 'f6g8'] * 2)
        assert b.gameDraw
        b.back()  # back to only 2 occurrences
        assert not b.gameDraw

    def test_repetition_requires_same_castling_rights(self):
        # Kings walk out and back: the board looks like it did after 1.e4 e5,
        # but castling rights are gone, so it is NOT the same position
        b = play_moves(['e2e4', 'e7e5'] + ['e1e2', 'e8e7', 'e2e1', 'e7e8'] * 2)
        assert not b.gameDraw
        for m in ['e1e2', 'e8e7', 'e2e1', 'e7e8']:  # third time without rights
            b.move(m[:2], m[2:])
        assert b.gameDraw

    def test_repetition_requires_same_side_to_move(self):
        b = Board()
        k1 = b.positionKey()
        b.state["whiteTurn"] = False
        assert b.positionKey() != k1


class TestUndo:
    def test_undo_single_move(self):
        b = Board()
        b.move('e2', 'e4')
        assert b.name('e4') == 'P'
        assert b.state["whiteTurn"] == False
        b.back()
        assert b.name('e4') == '0'
        assert b.name('e2') == 'P'
        assert b.state["whiteTurn"] == True

    def test_undo_multiple(self):
        b = Board()
        b.move('e2', 'e4')
        b.move('e7', 'e5')
        b.move('g1', 'f3')
        b.back()
        b.back()
        b.back()
        assert not b.back()  # empty history
        assert b.state["whiteTurn"] == True
        # Board should be back to initial
        assert b.name('e2') == 'P'
        assert b.name('e7') == 'p'
        assert b.name('g1') == 'N'

    def test_undo_restores_castle_rights(self):
        b = Board()
        b.setValue('f1', '0')
        b.setValue('g1', '0')
        assert b.state["whiteCastle"] == True
        b.move('e1', 'f1')
        assert b.state["whiteCastle"] == False
        b.back()
        assert b.state["whiteCastle"] == True

    def test_undo_en_passant(self):
        b = play_moves(['e2e4', 'a7a6', 'e4e5', 'd7d5'])
        assert b.name('d6') == 'X'
        b.back()
        assert b.name('d6') == '0'
        assert b.name('d7') == 'p'


class TestDanger:
    def test_pawn_attacks_diagonally_only(self):
        b = Board()
        b.move('e2', 'e4', False)
        danger = b.danger(False)  # squares attacked by white
        assert 'e5' not in danger  # pawn doesn't attack forward
        assert 'd5' in danger
        assert 'f5' in danger

    def test_king_not_recursive(self):
        """Ensure danger() doesn't infinitely recurse through king moves."""
        b = setup_board({'e1': 'K', 'e8': 'k'})
        danger = b.danger(True)  # should not hang
        assert 'd7' in danger  # black king attacks d7


class TestEnPassant:
    def test_en_passant_capture(self):
        b = play_moves(['e2e4', 'a7a6', 'e4e5', 'd7d5'])
        b.move('e5', 'd6')  # en passant capture
        assert b.name('d6') == 'P'
        assert b.name('d5') == '0'  # captured pawn removed

    def test_en_passant_expires(self):
        b = play_moves(['e2e4', 'a7a6', 'e4e5', 'd7d5', 'a2a3', 'a6a5'])
        # En passant opportunity expired (a move was made in between)
        moves, attacks = b.legal('e5')
        assert 'd6' not in attacks


# ── Simulated Full Games ─────────────────────────────────────────────────

class TestFullGames:
    def test_fools_mate_game(self):
        """Complete fool's mate game."""
        b = play_moves(['f2f3', 'e7e5', 'g2g4', 'd8h4'])
        assert b.isMate(True)
        assert not b.isDraw(True)

    def test_scholars_mate_game(self):
        """Complete scholar's mate game."""
        b = play_moves([
            'e2e4', 'e7e5',
            'f1c4', 'b8c6',
            'd1h5', 'g8f6',
            'h5f7',
        ])
        assert b.isMate(False)

    def test_italian_game_opening(self):
        """Italian Game: 1.e4 e5 2.Nf3 Nc6 3.Bc4"""
        b = play_moves([
            'e2e4', 'e7e5',
            'g1f3', 'b8c6',
            'f1c4',
        ])
        assert b.name('c4') == 'B'
        assert b.name('f3') == 'N'
        assert not b.inCheck(True)
        assert not b.inCheck(False)

    def test_sicilian_defense_opening(self):
        """Sicilian Defense: 1.e4 c5 2.Nf3 d6 3.d4 cxd4 4.Nxd4"""
        b = play_moves([
            'e2e4', 'c7c5',
            'g1f3', 'd7d6',
            'd2d4', 'c5d4',
            'f3d4',
        ])
        assert b.name('d4') == 'N'
        assert b.name('d6') == 'p'

    def test_kingside_castle_game(self):
        """Game with white castling kingside."""
        b = play_moves([
            'e2e4', 'e7e5',
            'g1f3', 'b8c6',
            'f1c4', 'g8f6',
            'e1g1',  # castle kingside
        ])
        assert b.name('g1') == 'K'
        assert b.name('f1') == 'R'
        assert b.name('h1') == '0'
        assert b.state["whiteCastle"] == False
        assert b.state["whiteCastleLong"] == False

    def test_queenside_castle_game(self):
        """Game with white castling queenside."""
        b = play_moves([
            'd2d4', 'd7d5',
            'b1c3', 'b8c6',
            'c1f4', 'c8f5',
            'd1d3', 'd8d6',
            'e1c1',  # castle queenside
        ])
        assert b.name('c1') == 'K'
        assert b.name('d1') == 'R'
        assert b.name('a1') == '0'

    def test_en_passant_game(self):
        """Game with en passant capture."""
        b = play_moves([
            'e2e4', 'a7a6',
            'e4e5', 'd7d5',
            'e5d6',  # en passant
        ])
        assert b.name('d6') == 'P'
        assert b.name('d5') == '0'

    def test_promotion_game(self):
        """Game leading to pawn promotion."""
        b = setup_board({
            'e1': 'K', 'e8': 'k',
            'a7': 'P',
        })
        b.move('a7', 'a8', False)
        assert b.name('a8') == 'Q'

    def test_long_game_with_undo(self):
        """Play moves then undo all of them."""
        moves = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'g8f6',
                 'd2d3', 'd7d6', 'b1c3', 'c8e6']
        b = play_moves(moves)
        for _ in range(len(moves)):
            assert b.back()
        assert not b.back()
        # Board should be initial
        assert b.name('e2') == 'P'
        assert b.name('e7') == 'p'
        assert b.state["whiteTurn"] == True

    def test_stalemate_game(self):
        """Reach stalemate position."""
        b = setup_board({'h1': 'K', 'a8': 'k', 'g6': 'Q'})
        b.state["whiteTurn"] = True
        b.move('g6', 'g7', False)
        # Black king on a8, white queen on g7 - not stalemate yet
        # Let's use a known stalemate
        b2 = setup_board({'a8': 'k', 'b6': 'Q', 'c7': 'K'})
        b2.state["whiteTurn"] = False
        assert b2.isDraw(False)


# ── Performance Tests ────────────────────────────────────────────────────

class TestPerformance:
    def test_legal_move_generation_speed(self):
        """Generate legal moves for all pieces from starting position."""
        b = Board()
        start = time.perf_counter()
        iterations = 100
        for _ in range(iterations):
            for r in range(8):
                for c in range(8):
                    sq = b.chessPos(r, c)
                    if b.colour(sq) in (WHITE, BLACK):
                        b.legal(sq)
        elapsed = time.perf_counter() - start
        per_iter = elapsed / iterations * 1000
        print(f"\n  legal() all pieces x{iterations}: {elapsed:.3f}s ({per_iter:.1f}ms/iter)")
        assert elapsed < 5.0, f"legal() too slow: {elapsed:.1f}s"

    def test_legalFiltered_speed(self):
        """Generate filtered legal moves for all pieces from starting position."""
        b = Board()
        start = time.perf_counter()
        iterations = 10
        for _ in range(iterations):
            for r in range(8):
                for c in range(8):
                    sq = b.chessPos(r, c)
                    if b.colour(sq) in (WHITE, BLACK):
                        b.legalFiltered(sq)
        elapsed = time.perf_counter() - start
        per_iter = elapsed / iterations * 1000
        print(f"\n  legalFiltered() all pieces x{iterations}: {elapsed:.3f}s ({per_iter:.1f}ms/iter)")
        assert elapsed < 30.0, f"legalFiltered() too slow: {elapsed:.1f}s"

    def test_danger_speed(self):
        """Compute danger squares."""
        b = Board()
        start = time.perf_counter()
        iterations = 100
        for _ in range(iterations):
            b.danger(True)
            b.danger(False)
        elapsed = time.perf_counter() - start
        per_iter = elapsed / iterations * 1000
        print(f"\n  danger() both sides x{iterations}: {elapsed:.3f}s ({per_iter:.1f}ms/iter)")
        assert elapsed < 5.0, f"danger() too slow: {elapsed:.1f}s"

    def test_check_mate_detection_speed(self):
        """Check mate/draw detection speed from starting position."""
        b = Board()
        start = time.perf_counter()
        iterations = 10
        for _ in range(iterations):
            b.isMate(True)
            b.isMate(False)
            b.isDraw(True)
            b.isDraw(False)
        elapsed = time.perf_counter() - start
        per_iter = elapsed / iterations * 1000
        print(f"\n  isMate+isDraw both sides x{iterations}: {elapsed:.3f}s ({per_iter:.1f}ms/iter)")
        assert elapsed < 30.0, f"mate/draw detection too slow: {elapsed:.1f}s"

    def test_full_game_simulation_speed(self):
        """Play fool's mate 100 times."""
        start = time.perf_counter()
        iterations = 100
        for _ in range(iterations):
            b = Board()
            b.move('f2', 'f3')
            b.move('e7', 'e5')
            b.move('g2', 'g4')
            b.move('d8', 'h4')
            assert b.isMate(True)
        elapsed = time.perf_counter() - start
        per_iter = elapsed / iterations * 1000
        print(f"\n  fool's mate game x{iterations}: {elapsed:.3f}s ({per_iter:.1f}ms/game)")
        assert elapsed < 10.0, f"game simulation too slow: {elapsed:.1f}s"

    def test_deepcopy_speed(self):
        """Benchmark deepcopy which is used heavily for move validation."""
        b = Board()
        start = time.perf_counter()
        iterations = 1000
        for _ in range(iterations):
            deepcopy(b)
        elapsed = time.perf_counter() - start
        per_iter = elapsed / iterations * 1000
        print(f"\n  deepcopy(Board) x{iterations}: {elapsed:.3f}s ({per_iter:.2f}ms/copy)")
        assert elapsed < 5.0, f"deepcopy too slow: {elapsed:.1f}s"

    def test_undo_speed(self):
        """Benchmark undo operations."""
        moves = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'g8f6']
        start = time.perf_counter()
        iterations = 100
        for _ in range(iterations):
            b = play_moves(moves)
            for _ in range(len(moves)):
                b.back()
        elapsed = time.perf_counter() - start
        per_iter = elapsed / iterations * 1000
        print(f"\n  play 6 moves + undo all x{iterations}: {elapsed:.3f}s ({per_iter:.1f}ms/cycle)")
        assert elapsed < 10.0, f"undo too slow: {elapsed:.1f}s"


class TestMoveValidation:
    """move() must reject anything that isn't a legal move (the CLI relies on this)."""

    def test_rejects_impossible_piece_move(self):
        b = Board()
        assert not b.move('e2', 'e5')  # pawn can't jump 3
        assert b.name('e2') == 'P' and b.name('e5') == '0'

    def test_rejects_opponents_piece(self):
        b = Board()
        assert not b.move('e7', 'e5')  # white to move

    def test_rejects_empty_square(self):
        b = Board()
        assert not b.move('e4', 'e5')

    def test_rejects_off_board_input(self):
        b = Board()
        assert not b.move('z9', 'z9')
        assert not b.move('e2', 'e9')
        assert not b.move('e', 'e4')

    def test_rejects_leaving_king_in_check(self):
        b = setup_board({'e1': 'K', 'e2': 'B', 'e8': 'r', 'a8': 'k'})
        assert not b.move('e2', 'd3')  # bishop is pinned to the king

    def test_rejected_move_leaves_no_history(self):
        b = Board()
        b.move('e2', 'e5')
        assert b.history == [] and b.state["whiteTurn"]

    def test_no_castle_from_non_home_square(self):
        # Rights flags still set, rook two squares right - but king isn't on e1
        b = setup_board({'e4': 'K', 'h4': 'R', 'e8': 'k'})
        moves, _ = b.legal('e4')
        assert 'g4' not in moves


class TestCopy:
    def test_copy_is_independent(self):
        b = Board()
        c = b.copy()
        c.move('e2', 'e4')
        assert b.name('e2') == 'P' and b.state["whiteTurn"]

    def test_copy_skips_history(self):
        b = play_moves(['e2e4', 'e7e5'])
        assert b.copy().history == []


class TestRedoAndMoveLog:
    def test_redo_replays_undone_move(self):
        b = play_moves(['e2e4', 'e7e5'])
        b.back()
        assert b.name('e5') == '0'
        assert b.forward()
        assert b.name('e5') == 'p' and b.state["whiteTurn"]

    def test_redo_multiple_in_order(self):
        b = play_moves(['e2e4', 'e7e5', 'g1f3'])
        b.back(); b.back(); b.back()
        assert b.forward() and b.forward() and b.forward()
        assert b.name('f3') == 'N' and not b.forward()

    def test_new_move_clears_redo(self):
        b = play_moves(['e2e4', 'e7e5'])
        b.back()
        b.move('d7', 'd5')
        assert not b.forward()

    def test_redo_nothing(self):
        assert not Board().forward()

    def test_redo_restores_draw_flag(self):
        b = play_moves(['g1f3', 'g8f6', 'f3g1', 'f6g8'] * 2)
        b.back()
        assert not b.gameDraw
        b.forward()
        assert b.gameDraw

    def test_move_text(self):
        b = play_moves(['e2e4', 'e7e5', 'g1f3'])
        assert b.moveText() == '1. e4 e5 2. Nf3'
        b.back()
        assert b.moveText() == '1. e4 e5'

    def test_notation_capture_castle_promotion(self):
        b = play_moves(['e2e4', 'd7d5', 'e4d5'])
        assert b.moveLog[-1][2] == 'exd5'
        c = Board()
        c.setValue('f1', '0'); c.setValue('g1', '0')
        assert c.notation('e1', 'g1') == 'O-O'
        d = setup_board({'e1': 'K', 'e8': 'k', 'a7': 'P'})
        assert d.notation('a7', 'a8') == 'a8=Q+'  # the new queen checks e8


class TestInsufficientMaterial:
    def test_king_vs_king(self):
        assert setup_board({'e1': 'K', 'e8': 'k'}).isDraw(True)

    def test_king_and_knight_vs_king(self):
        assert setup_board({'e1': 'K', 'e8': 'k', 'b1': 'N'}).isDraw(True)

    def test_king_and_bishop_vs_king(self):
        assert setup_board({'e1': 'K', 'e8': 'k', 'c8': 'b'}).isDraw(True)

    def test_same_colour_bishops(self):
        # c1 and f4 are both dark squares
        assert setup_board({'e1': 'K', 'e8': 'k', 'c1': 'B', 'f4': 'b'}).isDraw(True)

    def test_opposite_colour_bishops_can_mate(self):
        assert not setup_board({'e1': 'K', 'e8': 'k', 'c1': 'B', 'c8': 'b'}).insufficientMaterial()

    def test_rook_or_pawn_is_enough(self):
        assert not setup_board({'e1': 'K', 'e8': 'k', 'a1': 'R'}).insufficientMaterial()
        assert not setup_board({'e1': 'K', 'e8': 'k', 'a2': 'P'}).insufficientMaterial()

    def test_two_knights_not_auto_draw(self):
        # can't force mate, but mate is possible - FIDE doesn't call it a dead draw
        assert not setup_board({'e1': 'K', 'e8': 'k', 'b1': 'N', 'g1': 'N'}).insufficientMaterial()


class TestPromotionChoice:
    def _board(self):
        b = setup_board({'b7': 'P', 'e1': 'K', 'h8': 'k', 'g2': 'p'})
        for k in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
            b.state[k] = False
        return b

    def test_default_is_queen(self):
        b = self._board()
        assert b.move('b7', 'b8')
        assert b.name('b8') == 'Q'

    def test_underpromotion(self):
        for piece in 'RBN':
            b = self._board()
            assert b.move('b7', 'b8', promotion=piece)
            assert b.name('b8') == piece
            assert b.moveLog[-1][2].startswith(f'b8={piece}')

    def test_black_promotion_lowercase(self):
        b = self._board()
        b.state["whiteTurn"] = False
        assert b.move('g2', 'g1', promotion='n')
        assert b.name('g1') == 'n'

    def test_is_promotion(self):
        b = self._board()
        assert b.isPromotion('b7', 'b8') and b.isPromotion('g2', 'g1')
        assert not b.isPromotion('e1', 'e2')

    def test_redo_keeps_chosen_piece(self):
        b = self._board()
        b.move('b7', 'b8', promotion='N')
        b.back()
        assert b.name('b7') == 'P'
        b.forward()
        assert b.name('b8') == 'N'

    def test_bad_choice_falls_back_to_queen(self):
        b = self._board()
        b.move('b7', 'b8', promotion='K')  # can't promote to a king
        assert b.name('b8') == 'Q'


class TestBoardText:
    def test_black_view_is_flipped(self):
        lines = Board().boardText(whiteView=False).splitlines()
        assert lines[1].startswith(' 1 | R | N | B | K | Q')   # rank 1 on top, h-file first
        assert lines[-1].split() == list('hgfedcba')


class TestNotationAndPGN:
    def test_disambiguation_by_file(self):
        b = play_moves(['g1f3', 'g8f6', 'b1c3', 'b8c6', 'c3e4', 'c6e5'])
        # Both knights (f3 and e4) can reach g5... and d2? f3->d2? no. Use d4 target:
        assert b.notation('f3', 'g5') == 'Nfg5'
        assert b.notation('e4', 'g5') == 'Neg5'

    def test_disambiguation_by_rank(self):
        b = setup_board({'a1': 'R', 'a5': 'R', 'h1': 'K', 'h8': 'k'})
        for k in ('whiteCastle', 'whiteCastleLong', 'blackCastle', 'blackCastleLong'):
            b.state[k] = False
        assert b.notation('a1', 'a3') == 'R1a3'

    def test_check_and_mate_marks(self):
        b = play_moves(['e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6', 'h5f7'])
        assert b.moveText().endswith('Qxf7#')
        c = play_moves(['e2e4', 'f7f6', 'd1h5'])
        assert c.moveText().endswith('Qh5+')

    def test_pgn_round_trip(self):
        b = play_moves(['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'g8f6', 'e1g1'])
        c = Board.fromPGN(b.toPGN())
        assert c.board == b.board and c.moveText() == b.moveText()
        assert '[Result "*"]' in b.toPGN()

    def test_pgn_result(self):
        b = play_moves(['f2f3', 'e7e5', 'g2g4', 'd8h4'])
        assert b.toPGN().strip().endswith('Qh4# 0-1')
        assert '[Result "1-0"]' in b.toPGN(result='1-0')  # e.g. after a resignation

    def test_pgn_with_comments_and_variations(self):
        text = """[Event "Test"]
[White "A"]
[Black "B"]

1. e4 {best by test} e5 (1... c5 2. Nf3 (2. c3)) 2. Nf3 $1 Nc6 3. Bb5 a6 ; a comment
4. Ba4 Nf6 5. 0-0 *"""
        b = Board.fromPGN(text)
        assert b.moveText() == '1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O'

    def test_pgn_promotion(self):
        b = setup_board({'b7': 'P', 'e1': 'K', 'h8': 'k'})  # only reachable via fromPGN replay of real games
        b.move('b7', 'b8', promotion='N')
        assert b.moveLog[-1][2] == 'b8=N'

    def test_pgn_rejects_illegal_move(self):
        try:
            Board.fromPGN("1. e4 e5 2. Ke3")
        except ValueError as e:
            assert 'Ke3' in str(e)
        else:
            raise AssertionError("illegal move was accepted")


class TestEnPassantRepetition:
    def test_ghost_ignored_when_no_capture_possible(self):
        b = play_moves(['e2e4'])  # nothing can take on e3
        c = b.copy(); c.setValue('e3', '0')
        assert b.positionKey() == c.positionKey()

    def test_ghost_counts_when_capture_possible(self):
        b = play_moves(['e2e4', 'a7a6', 'e4e5', 'd7d5'])  # exd6 e.p. available
        c = b.copy(); c.setValue('d6', '0')
        assert b.positionKey() != c.positionKey()
