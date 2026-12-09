# Chess
Full-featured chess with an AI opponent: legal moves only, castling, en passant, promotion to any piece, check/checkmate, and every draw rule (stalemate, threefold repetition, fifty-move rule, insufficient material). Games save and load as standard PGN files that other chess programs can open.

**New: a C++ backend.** The rules and the AI now run on my own C++ chess engine, [chess-cpp](https://github.com/hivle/chess-cpp), which lives in this repo under `engine/`. The game itself is still Python and pygame. The engine is original work: there is deliberately **no Stockfish** or any other outside engine in here. That means the AI is nowhere near as strong as Stockfish, and that's fine: the point was to build the whole thing myself. See [The C++ engine](#the-c-engine) and [The AI](#the-ai).

| Playing the AI | Title screen |
|---|---|
| ![Game against the AI: selected bishop with its moves in green and a capture in red](screenshots/0.png) | ![Title screen with a demo game in the background and the AI level dial](screenshots/menu.png) |

| Game Review | Review summary |
|---|---|
| ![Game Review marking 3...Nf6 as a blunder, with an arrow showing the move that stops the mate](screenshots/review.png) | ![Game Review summary with accuracy and move grades](screenshots/review_summary.png) |

## Play in your browser
**https://hivle.github.io/chess/** — no download. The same pygame game runs in the browser using [pygbag](https://pygame-web.github.io/). The first visit downloads about 10–20 MB; after that it loads faster.

In the browser the C++ engine is compiled to WebAssembly and does the AI's thinking and Game Review in a Web Worker, so the page keeps running while it thinks. The rules there are the Python ones. Other differences from the desktop version: saved games are kept in your browser, and there's no Quit button (just close the tab).

To build the web version yourself: `pip install pygbag`, then `python build_web.py --serve` and open http://localhost:8000. `build_web/web.zip` is ready to upload to itch.io. If [Emscripten](https://emscripten.org/)'s `em++` is installed, the build includes the engine; without it the site still works and uses the Python AI.

## Download and play (no Python needed)
Ready-made apps are built automatically for every update to `main`:

1. Open the repo's **Actions** tab, click **Build apps**, then the latest run.
2. Under **Artifacts**, download the one for your system:
   - **Windows:** `Chess-windows.zip` → unzip → double-click `Chess.exe`.
     Windows may say "Windows protected your PC" because the app isn't signed: click **More info → Run anyway**.
   - **Mac:** `Chess-mac.zip` → unzip → **right-click** `Chess.app` → **Open** → **Open**
     (only needed the first time; the app isn't signed by Apple). Saved games go in your Documents folder.
   - **Linux:** `Chess-linux.tar.gz` → extract → double-click `Chess` (or run `./Chess`).

Version tags (e.g. `v1.0`) also publish these files on the repo's **Releases** page.

## Play from the source code
Double-click the launcher for your system. It needs [Python 3](https://www.python.org/downloads/) and installs pygame by itself the first time:
- **Windows:** `Chess.bat`
- **Mac:** `Chess.command`
- **Linux:** `chess.sh` (or run `./chess.sh --install` once to add Chess to your applications menu)

Or from a terminal:
```
pip install pygame
python build_engine.py   # optional: compile the C++ engine (needs g++ or clang++)
python play.py           # window version
python play_cli.py       # terminal version (no pygame needed)
```

Both can be started from any folder. Without the engine step everything still works, on the slower and weaker Python rules and AI.

### Build the app yourself
```
pip install pyinstaller pygame pillow
python build_engine.py
pyinstaller chess.spec --noconfirm
```
The app appears in `dist/`, with the engine inside it. `Chess --selftest` checks that a finished app finds its engine. PyInstaller builds for the system it runs on, so build on Windows for the `.exe`, on a Mac for the `.app`.

## Menu
The AI plays a demo game against itself in the background. The game modes are in the lower right; the settings in the lower left:
- **AI level dial** — the computer's strength, from 1 (easiest) to 10. Click or drag around the dial, or use the mouse wheel or **← / →**. Levels 1–3 are Easy, 4–6 Medium, 7–10 Hard.
- **Play as White / Black** — click to switch sides. As Black, the AI plays White and moves first.
- **Clock: off / 5 min / 10 min** — click to change the time per side.
- **Flip board: off / on** — in a 2 Player game, turn the board after every move so whoever is to move sits at the bottom. Press **F** during a game to switch it.
- **Play AI** — start a game against the computer at the dial's level. **2 Player** — two people at one screen.
- **Saved Games** — your saved games (see below).

## Saved games
Press **S** (or **Save**) during a game to save it. Each game gets its own save; saving the same game again updates it.

**Saved Games** (in the menu, or **L** / **Load** during a game) lists them newest first, with the date and time saved, who played (e.g. *Player vs Computer level 8*), how many moves, and the result or *In progress*. Pick one, then:
- **Continue** — carry on where you left off, with the same AI level, side and clock times
- **Review** — open it in Game Review
- **Delete** — press twice to confirm

Use the mouse, or **↑ / ↓**, **Enter** to continue, **Delete** to delete and **Esc** to go back.

Saves are ordinary PGN files in a `saved_games` folder (next to the game, next to `Chess.exe`, or in Documents for the Mac app), so other chess programs can open them too.

## Game Review
Like chess.com's Game Review: after a game ends, click **Review** (or pick a game under **Saved Games** and click Review). The AI grades every move as **Best**, **Excellent**, **Good**, **Inaccuracy**, **Mistake** or **Blunder** by how much winning chance it gave away, and works out each player's accuracy.

- The start position shows a summary: accuracy and how many moves of each grade each player made.
- Step through the game with **← / →**, jump with **Home / End**, or press **Space** to play it back automatically.
- Each move gets a coloured badge; when you didn't play the best move, a green arrow shows what the AI would have played.
- The strip along the top of the bottom bar shows who's winning.

The analysis runs in the background (about 10 seconds for a 40-move game), so you can start stepping through straight away. With the C++ engine it looks 5 half-moves ahead for every move (2 with the Python fallback), so it reliably catches blunders and missed tactics, but it isn't a grandmaster. In the terminal version, type `review`.

## Controls
- **Left click** — select piece / move
- **Promotion** — when a pawn reaches the last rank, pick a queen, knight, rook or bishop from the strip that drops down (click elsewhere to cancel)
- **Right click** — deselect
- **← / →** — undo / redo (in AI mode, your move and the AI's reply together; clocks rewind too)
- **R** — resign (press twice to confirm)
- **D** — offer a draw (the AI accepts only if it isn't doing better)
- **S** — save the game; **L** — open your saved games
- **Q** or **Esc** — back to the menu

The buttons in the bar under the board do the same as R, D, S and L. The window can be resized, and its title shows the latest moves.

In the terminal version, type moves like `e2e4` (add a letter to promote, e.g. `e7e8n`), or `undo`, `redo`, `moves`, `review`, `resign`, `draw`, `save`, `saves` (list your saved games), `load 2` / `delete 2` (game number 2 in that list), `help`, `quit`.

## The C++ engine
The engine is my own, written from scratch: [chess-cpp](https://github.com/hivle/chess-cpp). It is merged into this repo under `engine/` with `git subtree` (history included, no submodule) and is not modified here. No Stockfish, no other engine, no opening book.

How the pieces fit:

| Part | What it does |
|---|---|
| `engine/` | The engine: a `Board` class with the rules of chess, its own tests (`make -C engine test`, including perft move counts) |
| `native/chess_capi.*` | A small C interface around `Board`, so other languages can call it |
| `native/search.*` | The AI: evaluation and search, built on the engine's public interface |
| `build_engine.py` | Compiles all of that into one shared library (`.dll` / `.so` / `.dylib`) |
| `engine_native.py` | Loads the library into Python with `ctypes` |
| `game.py` | `Board`, the class the rest of the game uses. It asks the engine which moves are legal, whether a king is in check, and to make each move. Python keeps the game record: undo/redo, move notation, PGN, the repetition list. |
| `native/web/`, `engine_web.py` | The browser version: the engine as WebAssembly in a Web Worker |

**Fallback.** If the library isn't there (not built, no compiler, or `CHESS_BACKEND=python`), `game.py` uses its original pure-Python rules and `ai.py` its Python search. Nothing else changes. The apps from the **Build apps** workflow have the engine inside; `python play.py` from source needs `python build_engine.py` once to get it.

## The AI
The AI is deliberately home-made. It gives a casual player a real game, and it is far weaker than Stockfish or any serious engine.

**What it does** (`native/search.cc`): alpha-beta search with iterative deepening and a time budget, a transposition table, move ordering (captures first, then killer and history moves), null-move pruning, late-move reductions, a check extension and a capture search at the end of each line. It judges positions by material, piece placement, pawn structure (doubled, isolated and passed pawns) and king safety, and treats a repeated position or the fifty-move rule as a draw. Among moves it scores (nearly) the same it picks at random, so games vary.

**The dial.** Levels 1–5 look a fixed number of half-moves ahead (1, 1, 2, 3, 4), and the low ones choose loosely among near-equal moves so they make mistakes. Levels 6–10 think for a fixed time per move: 0.2, 0.5, 1, 2 and 4 seconds.

**Measured** (`python bench_ai.py`, on one 4-core Linux machine), against the previous Python AI on its Hard setting (3 half-moves deep):

| | Result over 10 games |
|---|---|
| C++ AI, 1 second per move (level 8) | 10 – 0 |
| C++ AI, 4 half-moves deep (level 5) | 9 – 1 |
| C++ AI, 2 half-moves deep (level 3) | 4.5 – 5.5 |

Speed: the Python AI searches about 22,000 positions a second, the C++ AI about 250,000 (12×), which takes it 6–9 half-moves deep in a second instead of 3. Ten games is a small sample, so read these as "clearly stronger", not as exact ratings. The matches used the depth or time shown with almost no randomness; dial levels 3 and 5 search the same depth but choose a little more loosely, so they play slightly weaker than these rows.

**Why not faster?** The search uses the engine exactly as it is, through its public interface, which checks each move's legality by copying the position. A search-specific move generator inside the engine would be several times faster; that would be a change to chess-cpp itself.

**The Python AI** (`ai.py`) is still there as the fallback: the same evaluation (the C++ one was ported from it number for number, and a test checks they agree), searched 1–3 half-moves deep.

## Run Tests
```
pip install pygame pytest
python build_engine.py                              # to test the C++ engine too
python -m pytest tests/ -v                          # uses the engine if it's built
CHESS_BACKEND=python python -m pytest tests/ -v     # the Python fallback
CHESS_BACKEND=native python -m pytest tests/ -v     # insist on the C++ engine
make -C engine test                                 # the engine's own tests
```
The whole suite passes on both backends. It includes tests that play random games on both and compare every legal move and position, and that the C++ and Python evaluations give the same number.
