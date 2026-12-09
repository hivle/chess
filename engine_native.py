"""Loads the C++ chess engine (engine/ + native/, built by build_engine.py) with
ctypes and wraps it in a small Python class.

    import engine_native
    if engine_native.available():
        g = engine_native.Game()                 # starting position
        g.move(52, 36)                           # e2e4 (squares are row * 8 + col, a8 = 0)
        best = g.search(time_ms=500)

The game can't run without it. When the library isn't there yet (a fresh copy
of the source), load() compiles it once with build_engine.py, which needs a
C++ compiler. If that fails, available() is False and load_error() says why.
"""
import ctypes
import os
import sys

ABI_VERSION = 2
_LIB_NAMES = {'win32': 'chessengine.dll', 'darwin': 'libchessengine.dylib'}

_lib = None
_error = None
_tried = False

IN_PROGRESS, WHITE_WINS, BLACK_WINS, DRAW = 0, 1, 2, 3
MATE_SCORE = 90000  # |score| above this means a forced mate


class _Limits(ctypes.Structure):
    _fields_ = [('max_depth', ctypes.c_int), ('time_ms', ctypes.c_int),
                ('max_nodes', ctypes.c_longlong), ('tie_margin', ctypes.c_int),
                ('seed', ctypes.c_uint), ('use_book', ctypes.c_int)]


class _SearchResult(ctypes.Structure):
    _fields_ = [('start', ctypes.c_int), ('end', ctypes.c_int), ('promotion', ctypes.c_int),
                ('score', ctypes.c_int), ('depth', ctypes.c_int), ('nodes', ctypes.c_longlong),
                ('time_ms', ctypes.c_int), ('equal_moves', ctypes.c_int)]

    @property
    def found(self) -> bool:
        return self.start >= 0

    @property
    def promotion_letter(self) -> str:
        """'Q', 'R', 'B' or 'N' ('Q' when the move isn't a promotion)."""
        return chr(self.promotion).upper() if self.promotion else 'Q'


def library_path() -> str | None:
    """Where the library should be: $CHESS_ENGINE_LIB, inside a PyInstaller app,
    or native/build/ next to this file."""
    name = _LIB_NAMES.get(sys.platform, 'libchessengine.so')
    candidates = []
    if os.environ.get('CHESS_ENGINE_LIB'):
        candidates.append(os.environ['CHESS_ENGINE_LIB'])
    bundle = getattr(sys, '_MEIPASS', None)  # set inside Chess.exe / Chess.app
    if bundle:
        candidates += [os.path.join(bundle, name), os.path.join(bundle, 'native', 'build', name)]
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, 'native', 'build', name))
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def load():
    """The loaded library, or None. Tries once and remembers the outcome."""
    global _lib, _error, _tried
    if _tried:
        return _lib
    _tried = True
    if sys.platform == 'emscripten':
        _error = "the browser version can't load native libraries"
        return None
    path = library_path() or _build()
    if path is None:
        return None
    try:
        lib = ctypes.CDLL(path)
        lib.ce_abi_version.restype = ctypes.c_int
        if lib.ce_abi_version() != ABI_VERSION:
            _error = f"{path} is version {lib.ce_abi_version()}, this game needs {ABI_VERSION}: rebuild it"
            return None
        _declare(lib)
    except (OSError, AttributeError) as e:
        _error = f"couldn't load {path}: {e}"
        return None
    _lib = lib
    return _lib


def _build() -> str | None:
    """First run from source: compile the library. Returns its path, or None
    with _error set."""
    global _error
    if getattr(sys, 'frozen', False):
        _error = "the engine library is missing from this app"
        return None
    try:
        import build_engine
        print("Building the chess engine (first run only)...", file=sys.stderr)
        build_engine.build(quiet=True)
    except (SystemExit, Exception) as e:  # no compiler, or the compiler failed
        _error = (f"the chess engine isn't built and couldn't be built here: {e}\n"
                  "It needs a C++ compiler (g++ or clang++; on Windows MinGW-w64, e.g. from MSYS2), "
                  "then: python build_engine.py\n"
                  "Or download the ready-made app instead - see README.md.")
        return None
    return library_path()


def available() -> bool:
    return load() is not None


def load_error() -> str | None:
    load()
    return _error


def _declare(lib):
    p, i, ip = ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int)
    signatures = {
        'ce_new': (p, []), 'ce_free': (None, [p]),
        'ce_set_fen': (i, [p, ctypes.c_char_p]), 'ce_get_fen': (i, [p, ctypes.c_char_p, i]),
        'ce_board': (None, [p, ctypes.c_char_p]), 'ce_white_to_move': (i, [p]),
        'ce_legal_from': (i, [p, i, ip, ip]), 'ce_legal_all': (i, [p, ip, i]),
        'ce_has_legal_move': (i, [p]), 'ce_in_check': (i, [p, i]),
        'ce_move': (i, [p, i, i, i]), 'ce_revert': (i, [p]), 'ce_result': (i, [p]),
        'ce_perft': (ctypes.c_longlong, [p, i]), 'ce_eval': (i, [p]),
        'ce_search': (i, [p, ctypes.POINTER(_Limits), ctypes.POINTER(_SearchResult)]),
        'ce_stop': (None, [p]),
        'ce_opening_name': (i, [p, ctypes.c_char_p, i]), 'ce_book_lines': (i, []),
    }
    for name, (restype, argtypes) in signatures.items():
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = restype, argtypes


def square_index(name: str) -> int:
    """'e4' -> 36 (row * 8 + col, row 0 = rank 8)."""
    return (ord('8') - ord(name[1])) * 8 + (ord(name[0]) - ord('a'))


def square_name(index: int) -> str:
    return chr(ord('a') + index % 8) + chr(ord('8') - index // 8)


class Game:
    """One game inside the C++ engine. Not safe to share between threads,
    except stop(), which is meant to be called from another thread."""

    def __init__(self, fen: str | None = None):
        self._lib = load()
        if self._lib is None:
            raise RuntimeError(f"chess engine library not available: {_error}")
        self._g = self._lib.ce_new()
        if not self._g:
            raise MemoryError("ce_new failed")
        self._ints = (ctypes.c_int * 32)()
        self._ints2 = (ctypes.c_int * 32)()
        if fen is not None and not self.set_fen(fen):
            raise ValueError(f"not a valid position: {fen!r}")

    def __del__(self):
        lib, g = getattr(self, '_lib', None), getattr(self, '_g', None)
        if lib is not None and g:
            lib.ce_free(g)
            self._g = None

    def set_fen(self, fen: str) -> bool:
        return bool(self._lib.ce_set_fen(self._g, fen.encode('ascii', 'replace')))

    def fen(self) -> str:
        buf = ctypes.create_string_buffer(128)
        n = self._lib.ce_get_fen(self._g, buf, 128)
        return buf.value.decode('ascii') if n >= 0 else ''

    def board(self) -> str:
        """The 64 squares as one string, a8 first; ' ' = empty."""
        buf = ctypes.create_string_buffer(64)
        self._lib.ce_board(self._g, buf)
        return buf.raw.decode('ascii')

    def white_to_move(self) -> bool:
        return bool(self._lib.ce_white_to_move(self._g))

    def legal_from(self, start: int) -> tuple[list[int], list[int]]:
        """(quiet destinations, capture destinations) of the piece on `start`."""
        n = self._lib.ce_legal_from(self._g, start, self._ints, self._ints2)
        return list(self._ints[:n % 256]), list(self._ints2[:n // 256])

    def legal_all(self) -> list[tuple[int, int]]:
        buf = (ctypes.c_int * 256)()
        n = min(self._lib.ce_legal_all(self._g, buf, 256), 256)
        return [(m // 64, m % 64) for m in buf[:n]]

    def has_legal_move(self) -> bool:
        return bool(self._lib.ce_has_legal_move(self._g))

    def in_check(self, white: bool) -> bool:
        return bool(self._lib.ce_in_check(self._g, int(white)))

    def move(self, start: int, end: int, promotion: str = 'q') -> bool:
        return bool(self._lib.ce_move(self._g, start, end, ord(promotion.lower()[:1] or 'q')))

    def revert(self) -> bool:
        return bool(self._lib.ce_revert(self._g))

    def result(self) -> int:
        return self._lib.ce_result(self._g)

    def perft(self, depth: int) -> int:
        return self._lib.ce_perft(self._g, depth)

    def evaluate(self) -> int:
        """Centipawns from White's side."""
        return self._lib.ce_eval(self._g)

    def opening(self) -> str:
        """The name of the opening this game has followed ('' if none), from
        the engine's opening book. Needs the game's moves to have been played
        on this object (not just a position set with set_fen)."""
        buf = ctypes.create_string_buffer(128)
        return buf.value.decode('utf-8', 'replace') if self._lib.ce_opening_name(self._g, buf, 128) > 0 else ''

    def search(self, max_depth: int = 64, time_ms: int = 0, max_nodes: int = 0,
               tie_margin: int = 0, seed: int = 0, use_book: bool = False) -> _SearchResult:
        """Find the best move. use_book: in a known opening, answer at once
        with a move from the opening book (its depth is then 0). ctypes
        releases Python's lock while the C++ code runs, so a search in a
        background thread doesn't freeze the window."""
        limits = _Limits(max_depth, time_ms, max_nodes, tie_margin, seed & 0xFFFFFFFF, int(bool(use_book)))
        result = _SearchResult()
        self._lib.ce_search(self._g, ctypes.byref(limits), ctypes.byref(result))
        return result

    def stop(self):
        """Make a search running on this game (in another thread) return quickly."""
        self._lib.ce_stop(self._g)
