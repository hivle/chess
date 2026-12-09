"""The C++ engine in the browser.

The web version can't load a native library, so build_web.py compiles the
engine to WebAssembly and the page loads it twice (see native/web/):

- on the page itself for the rules. Game below has the same methods as
  engine_native.Game, so game.py and ai.py use either without knowing which.
- in a Web Worker for the AI, so the page never freezes while it thinks.
  A search is sent with request() and polled each frame for the answer:

    if engine_web.ready():
        handle = engine_web.request(moves, fen, max_depth=4)
        ...each frame...
        answer = engine_web.poll(handle)   # None until it arrives

Outside a browser, available() and ready() are False.
"""
import json
import sys

_bridge = None
_checked = False


def _engine():
    """window.chessEngine, or None when there isn't one."""
    global _bridge, _checked
    if _checked:
        return _bridge
    _checked = True
    if sys.platform != 'emscripten':
        return None
    try:
        import platform as browser  # in pygbag this is the bridge to JavaScript
        candidate = browser.window.chessEngine
        str(candidate.status())     # raises if the page has no engine script
        _bridge = candidate
    except Exception:
        _bridge = None
    return _bridge


def status() -> str:
    """'ready', 'loading', 'error: ...', or 'absent' (not in a browser / no engine in the page)."""
    engine = _engine()
    if engine is None:
        return 'absent'
    try:
        return str(engine.status())
    except Exception as e:
        return f'error: {e}'


def ready() -> bool:
    return status() == 'ready'


def request(moves, fen: str, **limits):
    """Ask the worker to search. moves: the game so far as (start, end,
    promotion) with squares as names ('e2'); fen: the current position;
    limits: max_depth, time_ms, tie_margin, seed, max_nodes, use_book.
    Returns a handle for poll(), or None if the request couldn't be sent."""
    engine = _engine()
    if engine is None:
        return None

    def index(name):
        return (ord('8') - ord(name[1])) * 8 + (ord(name[0]) - ord('a'))

    try:
        message = {'moves': [[index(s), index(e), (promo or 'q').lower()] for s, e, promo in moves],
                   'fen': fen, 'limits': limits}
        return int(engine.request(json.dumps(message)))
    except Exception:
        return None


def poll(handle):
    """The answer to a request as a dict, or None if it hasn't arrived yet.
    Keys: ok, and when ok: start, end (square names; None if the side to move
    has no move), promotion ('Q', 'R', 'B' or 'N'), score (centipawns from
    White's side), depth, nodes, time_ms. When not ok: error."""
    engine = _engine()
    if engine is None or handle is None:
        return {'ok': False, 'error': 'no engine'}
    try:
        text = str(engine.poll(handle))
    except Exception as e:
        return {'ok': False, 'error': str(e)}
    if not text or text in ('undefined', 'null', 'None'):
        return None
    try:
        answer = json.loads(text)
    except ValueError:
        return {'ok': False, 'error': 'unreadable answer'}
    if answer.get('ok'):
        def name(i):
            return chr(ord('a') + i % 8) + chr(ord('8') - i // 8) if i >= 0 else None
        answer['start'], answer['end'] = name(answer['from']), name(answer['to'])
        answer['promotion'] = (answer.get('promotion') or 'q').upper()
    return answer


# --- Rules: the engine on the page itself (window.chessRules) ---

IN_PROGRESS, WHITE_WINS, BLACK_WINS, DRAW = 0, 1, 2, 3
MATE_SCORE = 90000  # |score| above this means a forced mate

_rules = None


def rules_status() -> str:
    """'ready', 'loading', 'error: ...', or 'absent'. The engine takes a moment
    to load after the page opens, so 'loading' can turn into 'ready'."""
    global _rules
    if _rules is not None:
        return 'ready'
    if sys.platform != 'emscripten':
        return 'absent'
    try:
        import platform as browser
        candidate = browser.window.chessRules
        state = str(candidate.status())
    except Exception:
        return 'absent'
    if state == 'ready':
        _rules = candidate
    return state


def available() -> bool:
    return rules_status() == 'ready'


def load_error() -> str | None:
    state = rules_status()
    return None if state == 'ready' else f"the engine in the page is {state}"


def square_index(name: str) -> int:
    """'e4' -> 36 (row * 8 + col, row 0 = rank 8)."""
    return (ord('8') - ord(name[1])) * 8 + (ord(name[0]) - ord('a'))


def square_name(index: int) -> str:
    return chr(ord('a') + index % 8) + chr(ord('8') - index // 8)


def _numbers(text) -> list[int]:
    return [int(n) for n in str(text).split(',') if n]


class SearchResult:
    """The same fields as engine_native's search result."""

    def __init__(self, answer: dict):
        self.start, self.end = int(answer['from']), int(answer['to'])
        self.promotion = ord(answer['promotion']) if answer.get('promotion') else 0
        self.score, self.depth = int(answer['score']), int(answer['depth'])
        self.nodes, self.time_ms = int(answer['nodes']), int(answer['time_ms'])
        self.equal_moves = int(answer['equal_moves'])

    @property
    def found(self) -> bool:
        return self.start >= 0

    @property
    def promotion_letter(self) -> str:
        return chr(self.promotion).upper() if self.promotion else 'Q'


class Game:
    """One game inside the engine: engine_native.Game for the browser."""

    def __init__(self, fen: str | None = None):
        if not available():
            raise RuntimeError(f"chess engine not available: {load_error()}")
        self._js = _rules
        self._g = int(self._js.create())
        if fen is not None and not self.set_fen(fen):
            raise ValueError(f"not a valid position: {fen!r}")

    def __del__(self):
        js, g = getattr(self, '_js', None), getattr(self, '_g', None)
        if js is not None and g:
            self._g = None
            try:
                js.free(g)
            except Exception:
                pass

    def set_fen(self, fen: str) -> bool:
        return bool(int(self._js.setFen(self._g, fen)))

    def fen(self) -> str:
        return str(self._js.fen(self._g))

    def board(self) -> str:
        return str(self._js.board(self._g))

    def white_to_move(self) -> bool:
        return bool(int(self._js.whiteToMove(self._g)))

    def legal_from(self, start: int) -> tuple[list[int], list[int]]:
        quiet, _, captures = str(self._js.legalFrom(self._g, start)).partition('|')
        return _numbers(quiet), _numbers(captures)

    def legal_all(self) -> list[tuple[int, int]]:
        return [(m // 64, m % 64) for m in _numbers(self._js.legalAll(self._g))]

    def has_legal_move(self) -> bool:
        return bool(int(self._js.hasLegalMove(self._g)))

    def in_check(self, white: bool) -> bool:
        return bool(int(self._js.inCheck(self._g, 1 if white else 0)))

    def move(self, start: int, end: int, promotion: str = 'q') -> bool:
        return bool(int(self._js.move(self._g, start, end, promotion.lower()[:1] or 'q')))

    def revert(self) -> bool:
        return bool(int(self._js.revert(self._g)))

    def result(self) -> int:
        return int(self._js.result(self._g))

    def perft(self, depth: int) -> int:
        return int(self._js.perft(self._g, depth))

    def evaluate(self) -> int:
        return int(self._js.evaluate(self._g))

    def opening(self) -> str:
        return str(self._js.opening(self._g))

    def search(self, max_depth: int = 64, time_ms: int = 0, max_nodes: int = 0,
               tie_margin: int = 0, seed: int = 0, use_book: bool = False) -> SearchResult:
        """Search right here on the page, which freezes it until the answer
        is there: only for very short searches. The game's own AI moves go to
        the worker instead (request / poll above)."""
        limits = {'max_depth': max_depth, 'time_ms': time_ms, 'max_nodes': max_nodes,
                  'tie_margin': tie_margin, 'seed': seed & 0xFFFFFFFF, 'use_book': bool(use_book)}
        return SearchResult(json.loads(str(self._js.search(self._g, json.dumps(limits)))))

    def stop(self):
        """Nothing to stop: a search on the page finishes before anything else runs."""
