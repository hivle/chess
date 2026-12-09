# chess-cpp

[![build](https://github.com/hivle/chess-cpp/actions/workflows/build.yml/badge.svg)](https://github.com/hivle/chess-cpp/actions/workflows/build.yml)

A chess game written in C++ with a terminal CLI, a graphical interface (a native window on Windows, X11 on Linux) and a browser version.

## Dependencies

Install the required packages:

```bash
# Ubuntu / Debian
sudo apt-get install -y g++ make libx11-dev

# Fedora / RHEL
sudo dnf install -y gcc-c++ make libX11-devel

# Arch
sudo pacman -S gcc make libx11

# macOS (Homebrew) — CLI only, GUI not supported on macOS
brew install gcc make
```

## Build

```bash
make        # build both CLI and GUI
make cli    # CLI only (no libX11 needed)
make gui    # GUI only
make test   # run the engine tests
make clean  # remove build artifacts
```

## Play

### CLI
```bash
./chess
```

| Input | Action |
|-------|--------|
| `e2e4` | Move piece from e2 to e4 |
| `e7e8q` | Move with pawn promotion (q/r/b/n) |
| `e2` | Show legal moves for piece at e2 |
| `z` / `back` / `undo` | Undo last move |
| `fen` | Print the position as [FEN](https://en.wikipedia.org/wiki/Forsyth%E2%80%93Edwards_Notation) |
| `fen <text>` | Set up a position from FEN |
| `h` / `help` | Show help |
| `q` / `exit` | Quit |

Legal moves are highlighted on the board — green for free squares, red for captures.

### GUI
```bash
make gui
.\chess-gui     # Windows: opens a native window (no extra libraries needed)
./chess-gui     # Linux: X11 window
```

On Linux, if you get `cannot open display`, run `export DISPLAY=:0 && ./chess-gui`.
The Windows window can be resized; the board scales to fit.

| Action | Control |
|--------|---------|
| Select piece | Left-click |
| Move piece | Left-click a highlighted square |
| Deselect | Right-click |
| Undo | `Z` |
| Quit | `Esc` |

Click a piece to see its legal moves highlighted (green dots = free, red border = capture). Pawn promotion opens a dialog to choose the piece.

### Browser
The same engine, compiled to WebAssembly, with the board drawn by `web/index.html`.
Every push to `main` builds it and publishes it to GitHub Pages (see `.github/workflows/web.yml`).

A start screen asks who you want to play and with which color:
- **A person**: two players share the screen; the board faces the color you pick.
- **Stockfish**: play the computer, at level 1 (beginner) to 8 (full strength).
  Against Stockfish, **Undo** takes back its reply too, so it is your turn again.

Your choices are remembered for next time. Click or tap to select and move.
**Undo** (`Z`) and **New game** (`N`) are buttons under the board; New game brings back the
start screen (with **Back to game** if you opened it by mistake).

To build it yourself you need [Emscripten](https://emscripten.org/docs/getting_started/downloads.html) and `curl`:

```bash
make web                               # result is in build/web/
python3 -m http.server -d build/web    # then open http://localhost:8000
```

The computer opponent is [Stockfish](https://stockfishchess.org) 19, using the single-threaded
"lite" WebAssembly build from [Stockfish.js](https://github.com/nmrugg/stockfish.js) (about 1.8 MB),
which runs on any static host. Stockfish is free software under the GNU GPL v3. It is not stored in
this repo: `make web` downloads it with `web/fetch-stockfish.sh`, which checks every file against a
pinned checksum, and the build includes Stockfish's license next to it.

## Rules supported

- All standard moves (pawns, knights, bishops, rooks, queens, kings)
- Castling (kingside and queenside)
- En passant
- Pawn promotion
- Check and checkmate detection
- Stalemate detection
- Fifty-move draw rule
- Threefold repetition draw rule
- Insufficient material draw (e.g. king vs king, king and knight vs king)

## Tests

```bash
make test
```

`tests.cc` plays known games (Fool's Mate, Scholar's Mate, Sam Loyd's stalemate, repetition draws),
checks individual rules (castling, en passant, promotion, pins, FEN), and runs **perft**: it counts every
possible sequence of legal moves from six standard positions and compares the totals with the published
values (e.g. 4,865,609 sequences five moves deep from the start). A bug in any rule changes those numbers.

Extra build options:

```bash
make WERROR=1                    # treat compiler warnings as errors
make clean && make test SANITIZE=1   # Linux/macOS: also catch memory errors and undefined behavior
```

Every push to GitHub runs all of this automatically on Linux and Windows
(see the **Actions** tab). The Windows run also produces ready-to-run `chess.exe` and
`chess-gui.exe` files you can download from the run's summary page.
