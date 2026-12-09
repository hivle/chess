"""The C++ engine in the browser.

The web version can't load a native library, so build_web.py compiles the
engine to WebAssembly and the page runs it in a Web Worker (see native/web/).
This module is the Python side: it sends a search request through pygbag's
JavaScript bridge and is polled each frame for the answer, so the page never
freezes while the AI thinks.

    if engine_web.ready():
        handle = engine_web.request(moves, fen, max_depth=4)
        ...each frame...
        answer = engine_web.poll(handle)   # None until it arrives

Everywhere except in a browser with the engine loaded, ready() is False and
the game uses its Python AI.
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
    limits: max_depth, time_ms, tie_margin, seed, max_nodes.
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
