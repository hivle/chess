"""Game review analysis tests (no pygame needed)."""
from review import review_moves, accuracy, summary, win_percent, move_accuracy, classify, eval_text


def moves_of(*uci):
    return [(m[:2], m[2:4], 'Q') for m in uci]


def test_scholars_mate_blunder_found():
    rv = review_moves(moves_of('e2e4', 'e7e5', 'f1c4', 'b8c6', 'd1h5', 'g8f6', 'h5f7'))
    assert rv[5].san == 'Nf6' and rv[5].label == 'Blunder'
    assert rv[5].bestSan in ('g6', 'Qe7', 'Qf6')  # anything that stops Qxf7#
    assert rv[6].label == 'Best' and rv[6].san == 'Qxf7#'


def test_fools_mate():
    rv = review_moves(moves_of('f2f3', 'e7e5', 'g2g4', 'd8h4'))
    assert rv[2].label == 'Blunder'


def test_best_move_has_no_loss():
    rv = review_moves(moves_of('e2e4', 'd7d5', 'e4d5'))
    assert all(r.drop >= 0 for r in rv)
    for r in rv:
        if r.label == 'Best':
            assert r.accuracy > 97  # Best allows up to 0.5% loss


def test_win_percent_shape():
    assert win_percent(0) == 50
    assert win_percent(300) > 70 and win_percent(-300) < 30
    assert win_percent(99999) > 99.9


def test_classify_thresholds():
    assert classify(0, True) == 'Best'
    assert classify(1, False) == 'Excellent'
    assert classify(4, False) == 'Good'
    assert classify(7, False) == 'Inaccuracy'
    assert classify(12, False) == 'Mistake'
    assert classify(40, False) == 'Blunder'


def test_accuracy_and_summary():
    rv = review_moves(moves_of('f2f3', 'e7e5', 'g2g4', 'd8h4'))
    assert accuracy(rv, True) < accuracy(rv, False)  # White blundered
    counts = summary(rv)
    assert sum(w + b for w, b in counts.values()) == 4
    assert accuracy([], True) is None


def test_move_accuracy_bounds():
    assert move_accuracy(0) > 99.99  # lichess formula: 99.9999 for a perfect move
    assert move_accuracy(100) == 0


def test_eval_text():
    assert eval_text(40) == '0.4' and eval_text(-120) == '-1.2'
    assert eval_text(100000) == 'Mate' and eval_text(-100000) == '-Mate'


def test_stop_early():
    rv = review_moves(moves_of('e2e4', 'e7e5', 'g1f3'), should_stop=lambda: True)
    assert rv == []
