"""Saved games: one PGN file per game in a "saved_games" folder.

Each file is a normal PGN that other chess programs can open. A few extra
headers let this game resume exactly where it left off:
  Time          when it was saved (standard PGN tag)
  Mode          "2 Player", "AI Easy", "AI Medium" or "AI Hard"
  AILevel       the AI's difficulty on the dial, 1-10 (games against the AI)
  Player        the colour the human played against the AI ("White"/"Black")
  TimeControl   seconds per side, or "-" for no clock (standard PGN tag)
  WhiteClock / BlackClock   seconds left on each clock
"""
import datetime
import os
import re
import sys
from dataclasses import dataclass, field
from game import Board

FOLDER = 'saved_games'
MODES = {0: "2 Player", 1: "AI Easy", 2: "AI Medium", 3: "AI Hard"}

# In a web browser (pygbag) files vanish when the tab closes, so each save is
# also kept in the browser's localStorage and put back as a file on start.
WEB = sys.platform == 'emscripten'
STORAGE_PREFIX = 'chess-save:'
_restored = False


def _storage():
    """The browser's localStorage, or None outside a browser."""
    if not WEB:
        return None
    try:
        import platform as browser  # pygbag's bridge to JavaScript
        return browser.window.localStorage
    except Exception:
        return None


def _restoreFromBrowser(directory: str):
    """Write every save kept in localStorage back into the folder (once)."""
    global _restored
    store = _storage()
    if store is None or _restored:
        return
    _restored = True
    try:
        for i in range(int(store.length)):
            key = str(store.key(i))
            if key.startswith(STORAGE_PREFIX):
                path = os.path.join(directory, os.path.basename(key[len(STORAGE_PREFIX):]))
                if not os.path.exists(path):
                    with open(path, 'w', encoding='utf-8') as f:
                        f.write(str(store.getItem(key)))
    except Exception:
        pass  # saving still works for this visit; it just won't remember older ones


def _keepInBrowser(path: str):
    store = _storage()
    if store is not None:
        try:
            with open(path, encoding='utf-8') as f:
                store.setItem(STORAGE_PREFIX + os.path.basename(path), f.read())
        except Exception:
            pass


def _forgetInBrowser(path: str):
    store = _storage()
    if store is not None:
        try:
            store.removeItem(STORAGE_PREFIX + os.path.basename(path))
        except Exception:
            pass


@dataclass
class SaveInfo:
    path: str
    saved: datetime.datetime
    white: str
    black: str
    result: str          # '1-0', '0-1', '1/2-1/2' or '*' (still going)
    moves: int           # half-moves (plies)
    headers: dict = field(default_factory=dict)

    @property
    def mode(self) -> int:
        """AI level (0 = two players) the game was played at."""
        for level, name in MODES.items():
            if self.headers.get("Mode") == name:
                return level
        return 0

    @property
    def level(self) -> int | None:
        """The AI's dial level (1-10), or None if the save doesn't say."""
        try:
            return int(self.headers["AILevel"])
        except (KeyError, ValueError):
            return None

    @property
    def playerWhite(self) -> bool:
        return self.headers.get("Player", "White") != "Black"

    @property
    def clocks(self):
        """(white seconds, black seconds) left, or None if there was no clock."""
        try:
            return float(self.headers["WhiteClock"]), float(self.headers["BlackClock"])
        except (KeyError, ValueError):
            return None

    @property
    def timeControl(self):
        try:
            return int(self.headers["TimeControl"])
        except (KeyError, ValueError):
            return None

    def describe(self) -> str:
        """e.g. 'Player vs Computer (Hard), 23 moves'."""
        full = (self.moves + 1) // 2
        return f"{self.white} vs {self.black}, {full} move{'s' if full != 1 else ''}"

    def resultText(self) -> str:
        return {"1-0": "White won", "0-1": "Black won", "1/2-1/2": "Draw"}.get(self.result, "In progress")


def folder(base: str) -> str:
    """The saved-games folder inside base, created if needed. An old single
    saved_game.pgn in base is moved in, so earlier saves aren't lost."""
    path = os.path.join(base, FOLDER)
    os.makedirs(path, exist_ok=True)
    _restoreFromBrowser(path)
    old = os.path.join(base, 'saved_game.pgn')
    if os.path.isfile(old):
        stamp = datetime.datetime.fromtimestamp(os.path.getmtime(old))
        os.replace(old, _freeName(path, stamp))
    return path


def _freeName(directory: str, when: datetime.datetime) -> str:
    base = when.strftime("%Y-%m-%d_%H-%M-%S")
    path, n = os.path.join(directory, base + ".pgn"), 2
    while os.path.exists(path):
        path, n = os.path.join(directory, f"{base}_{n}.pgn"), n + 1
    return path


def _headers(text: str) -> dict:
    return dict(re.findall(r'\[\s*(\w+)\s+"([^"]*)"\s*\]', text))


def _countMoves(text: str) -> int:
    body = re.sub(r'\[[^\]]*\]|\{[^}]*\}|;[^\n]*', ' ', text)
    while re.search(r'\([^()]*\)', body):
        body = re.sub(r'\([^()]*\)', ' ', body)
    body = re.sub(r'\$\d+|\d+\.(\.\.)?', ' ', body)
    return len([t for t in body.split() if t not in ('1-0', '0-1', '1/2-1/2', '*')])


def read_info(path: str) -> SaveInfo:
    """Summary of one save, read cheaply (without replaying the moves)."""
    with open(path, encoding='utf-8') as f:
        return text_info(f.read(), path)


def text_info(text: str, path: str | None = None) -> SaveInfo:
    """Summary of a save from its PGN text (path: the file it is in, if any)."""
    h = _headers(text)
    try:
        saved = datetime.datetime.strptime(f"{h['Date']} {h.get('Time', '00:00:00')}", "%Y.%m.%d %H:%M:%S")
    except (KeyError, ValueError):
        saved = datetime.datetime.fromtimestamp(os.path.getmtime(path)) if path else datetime.datetime.now()
    return SaveInfo(path, saved, h.get("White", "White"), h.get("Black", "Black"),
                    h.get("Result", "*"), _countMoves(text), h)


def list_saves(base: str) -> list[SaveInfo]:
    """Every saved game, newest first. Unreadable files are skipped."""
    d = folder(base)
    saves = []
    for name in os.listdir(d):
        if name.lower().endswith('.pgn'):
            try:
                saves.append(read_info(os.path.join(d, name)))
            except (OSError, UnicodeDecodeError):
                pass
    return sorted(saves, key=lambda s: s.saved, reverse=True)


def game_pgn(board: Board, result: str | None = None,
             white: str = "White", black: str = "Black", mode: int = 0, playerWhite: bool = True,
             timeControl: int | None = None, clocks=None, level: int | None = None) -> str:
    """The game as the PGN text of a save, with the headers described above."""
    extra = {"Mode": MODES.get(mode, "2 Player"), "Player": "White" if playerWhite else "Black",
             "TimeControl": str(timeControl) if timeControl else "-"}
    if mode and level:
        extra["AILevel"] = str(level)
    if clocks and clocks[0] is not None:
        extra["WhiteClock"], extra["BlackClock"] = f"{clocks[0]:.1f}", f"{clocks[1]:.1f}"
    return board.toPGN(result, white, black, extra)


def save_game(base: str, board: Board, path: str | None = None, result: str | None = None, **details) -> str:
    """Write the game to path (a new file if None) and return the path.
    details: who played and how, as for game_pgn()."""
    path = path or _freeName(folder(base), datetime.datetime.now())
    with open(path, 'w', encoding='utf-8') as f:
        f.write(game_pgn(board, result, **details))
    _keepInBrowser(path)
    return path


def load_game(path: str) -> tuple[Board, SaveInfo]:
    """The game in a save (replayed through the rules) and its summary."""
    with open(path, encoding='utf-8') as f:
        board = Board.fromPGN(f.read())
    return board, read_info(path)


def delete_save(path: str):
    os.remove(path)
    _forgetInBrowser(path)
