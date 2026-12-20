# Chess
Full-featured chess with an AI opponent: legal moves only, castling, en passant, promotion to any piece, check/checkmate, and every draw rule (stalemate, threefold repetition, fifty-move rule, insufficient material). Games save and load as standard PGN files that other chess programs can open.

**Play it now: https://hivle.github.io/chess/** (no download; works on a phone).

**The AI plays at about 1950 Elo**, strong club-player level, at full strength. There are six levels, from about 800 (beginner) up to that, each labelled on the dial with the rating it was measured at over hundreds of games against a rated opponent ([details](#the-ai)).

**What it is built with:**

| Part | Technology |
|---|---|
| Chess engine: rules, search, opening book | C++17, written from scratch (no outside engine) |
| Desktop app | Python and pygame, calling the engine through a C interface with `ctypes`; packaged with PyInstaller for Windows, macOS and Linux |
| Web version | JavaScript on an HTML5 canvas; the same engine compiled to WebAssembly with Emscripten, with the AI in a Web Worker |
| Terminal version | Python |
| Engine interface | UCI, so it plugs into other chess programs |
| Tests | pytest (about 250 tests), the engine's own C++ tests with perft counts, a headless-browser test of the web version |
| Automation | GitHub Actions: builds and tests the apps on three systems, builds and deploys the website |

**A C++ backend.** The rules and the AI run on my own C++ chess engine, which started as [chess-cpp](https://github.com/hivle/chess-cpp) and now lives and is developed in this repo under `engine/`. The window, menus and saved games are Python and pygame. The engine is original work: there is deliberately **no Stockfish** or any other outside engine in here. That means the AI is nowhere near as strong as Stockfish (about 1950 Elo against well over 3000), and that's fine: the point was to build the whole thing myself. See [The C++ engine](#the-c-engine) and [The AI](#the-ai).

**Latest update:** the engine got a fast move generator (the AI searches about 4.5× more positions a second), an opening book and a UCI interface, and its rating was measured; the old Python rules and Python AI were removed so the C++ engine is the only one; there are sound effects; and the [web version](#play-in-your-browser) was rewritten for HTML5 canvas: the same game, loading in a second instead of downloading Python first.

| Playing the AI | Title screen |
|---|---|
| ![Game against the AI: selected bishop with its moves in green and a capture in red](screenshots/0.png) | ![Title screen with a demo game in the background and the AI level dial](screenshots/menu.png) |

| Game Review | Review summary |
|---|---|
| ![Game Review marking 3...Nf6 as a blunder, with an arrow showing the move that stops the mate](screenshots/review.png) | ![Game Review summary with accuracy and move grades](screenshots/review_summary.png) |

## Play in your browser
**https://hivle.github.io/chess/** — no download, and it starts in a second or two.

The web version is the same game drawn on an HTML5 canvas in JavaScript (`web/`): the same menu and AI level dial, clocks, saved games, Game Review, sounds and openings, laid out pixel for pixel like the desktop app. It works with a mouse, a keyboard or a touch screen. On a tall screen, such as a phone held upright, the space under the board holds Undo, Redo, Flip, Sound and Menu buttons and the list of moves; in a Game Review, tapping a move in the list jumps to it. Saved games are kept in your browser, and there's no Quit button (just close the tab). If the site it is shown on opens the game in a new tab, it carries on from where it was (the game keeps its current state in the browser's storage).

Underneath it is the same C++ engine, compiled to WebAssembly. The page asks it for the rules directly, and a second copy in a Web Worker does the AI's thinking and Game Review, so the page never freezes.

(An earlier web version ran the Python game itself in the browser with pygbag. It looked the same but had to download 10–20 MB of Python and pygame first; the canvas version replaced it.)

To build the website yourself you need [Emscripten](https://emscripten.org/) (`em++`, to compile the engine); then `python build_web.py --serve` and open http://localhost:8000. `build_web/web.zip` is ready to upload to itch.io.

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
Double-click the launcher for your system:
- **Windows:** `Chess.bat`
- **Mac:** `Chess.command`
- **Linux:** `chess.sh` (or run `./chess.sh --install` once to add Chess to your applications menu)

It needs [Python 3](https://www.python.org/downloads/) and a C++ compiler (Linux: `sudo apt install g++`; Mac: `xcode-select --install`; Windows: MinGW-w64, for example from [MSYS2](https://www.msys2.org/)). The first run installs pygame and compiles the chess engine, which takes a few seconds. If you'd rather not install a compiler, use the ready-made apps above: they have the engine inside.

Or from a terminal:
```
pip install pygame
python play.py           # window version
python play_cli.py       # terminal version (no pygame needed)
```

Both can be started from any folder, and both compile the engine by themselves the first time (`python build_engine.py` does the same by hand).

### Build the app yourself
```
pip install pyinstaller pygame pillow
pyinstaller chess.spec --noconfirm
```
The app appears in `dist/`, with the engine inside it. `Chess --selftest` checks that a finished app finds its engine. PyInstaller builds for the system it runs on, so build on Windows for the `.exe`, on a Mac for the `.app`.

## Menu
The AI plays a demo game against itself in the background. The game modes are in the lower right; the settings in the lower left:
- **AI level dial** — the computer's strength, in six levels from about 800 Elo (beginner) to about 1950 (the engine at full strength). The dial shows the level's rating. Click or drag around it, or use the mouse wheel or **← / →**.
- **Play as White / Black** — click to switch sides. As Black, the AI plays White and moves first.
- **Clock** — click to step through: off, 5 min, 10 min, and three with an increment: 3 min +2, 5 min +3, 10 min +5. The second number is seconds added to your clock after each move you make.
- **Flip board: off / on** — in a 2 Player game, turn the board after every move so whoever is to move sits at the bottom. Press **F** during a game to switch it.
- **Sound: on / off** — the sound effects: a knock for a move, and different sounds for a capture, castling, check, promotion and the end of the game. Press **M** at any time to switch them.
- **Play AI** — start a game against the computer at the dial's level. **2 Player** — two people at one screen.
- **Saved Games** — your saved games (see below).

## Saved games
Press **S** (or **Save**) during a game to save it. Each game gets its own save; saving the same game again updates it.

**Saved Games** (in the menu, or **L** / **Load** during a game) lists them newest first, with the date and time saved, who played (e.g. *Player vs Computer level 4*), how many moves, and the result or *In progress*. Pick one, then:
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
- **Save** (or **S**) saves the whole game to Saved Games, wherever you have stepped to. A game you saved while playing is brought up to date rather than saved twice, and a game opened from Saved Games is already there.

The analysis runs in the background and takes a second or two, so you can start stepping through straight away. It looks 5 half-moves ahead for every move, so it reliably catches blunders and missed tactics, but it isn't a grandmaster. In the terminal version, type `review`.

## Controls
- **Left click** — select piece / move
- **Drag** — hold a piece, carry it to a square and let go to move it (mouse or finger). Let go anywhere else and it goes back, still selected; **Esc** or a right click also puts it back
- **Promotion** — when a pawn reaches the last rank, pick a queen, knight, rook or bishop from the strip that drops down (click elsewhere to cancel)
- **Right click** — deselect
- **← / →** — undo / redo (in AI mode, your move and the AI's reply together; clocks rewind too)
- **R** — resign (press twice to confirm)
- **D** — offer a draw (the AI accepts only if it isn't doing better)
- **S** — save the game; **L** — open your saved games
- **M** — sound on / off
- **Q** or **Esc** — back to the menu

The buttons in the bar under the board do the same as R, D, S and L. The window can be resized, and its title shows the latest moves.

In the terminal version, type moves like `e2e4` (add a letter to promote, e.g. `e7e8n`), or `undo`, `redo`, `moves`, `review`, `resign`, `draw`, `save`, `saves` (list your saved games), `load 2` / `delete 2` (game number 2 in that list), `help`, `quit`.

## The C++ engine
The engine is my own, written from scratch. It began as a separate project, [chess-cpp](https://github.com/hivle/chess-cpp), and was merged into this repo under `engine/` with `git subtree` (history included, no submodule). It is now developed here. No Stockfish and no other engine; its opening book is a hand-written list in this repo.

There is one implementation of chess in this project, and it is this engine. The desktop apps, the terminal version and the web version all ask it which moves are legal, whether a king is in check, and what the computer should play. (Until recently the game also carried its original Python rules and a Python AI as a fallback; they were removed once the engine ran everywhere.)

How the pieces fit:

| Part | What it does |
|---|---|
| `engine/` | The engine: a `Board` class with the rules of chess, and its own tests (`make -C engine test`, including perft move counts) |
| `native/chess_capi.*` | A small C interface around `Board`, so other languages can call it |
| `native/search.*` | The AI: evaluation and search |
| `native/uci.cc` | The engine as a UCI program, for chess GUIs and engine-vs-engine matches (`bench_elo.py` measures its rating with it) |
| `native/openings.txt`, `native/book.*` | The opening book: about 140 common openings by name, and the code that plays from them. `make_book.py` checks every move is legal and turns the list into `book_data.h` for the engine |
| `build_engine.py` | Compiles all of that into one shared library (`.dll` / `.so` / `.dylib`) |
| `engine_native.py` | Loads the library into Python with `ctypes` |
| `native/web/` | The same engine in the browser, as WebAssembly: on the page for the rules, in a Web Worker for the AI |
| `game.py` | `Board`, the class the rest of the game uses. The engine decides the rules; Python keeps the game record: undo/redo, move notation, PGN, the repetition list. |
| `ai.py`, `review.py` | Difficulty levels and Game Review, on top of the engine's search |
| `play.py`, `ui_*.py` | The pygame window: board and game loop in `play.py`; menu, saved games, review screens and sound in their own files |
| `sounds/`, `make_sounds.py` | The sound effects. They are generated from scratch by `make_sounds.py` (decaying tones and a little noise), so there are no outside audio files here |
| `web/` | The web version: the game again in JavaScript on an HTML5 canvas (`app.js` and `screens.js` mirror `play.py` and `ui_*.py`; `model.js` mirrors `game.py`, `savegames.py` and `review.py`). `make_font_metrics.py` measures how pygame spaces the font, so both versions lay text out identically |

## The AI
The AI is deliberately home-made. It plays at about 1950 Elo on its Hard levels, a strong club player (see **Rating** below): a real game for most people, and far weaker than Stockfish or any serious engine.

**What it does** (`native/search.cc`): alpha-beta search with iterative deepening and a time budget, a transposition table, move ordering (captures first, then killer and history moves), null-move pruning, late-move reductions, a check extension and a capture search at the end of each line. It judges positions by material, piece placement, pawn structure (doubled, isolated and passed pawns) and king safety, and treats a repeated position or the fifty-move rule as a draw. Among moves it scores (nearly) the same it picks at random, so games vary.

**Openings.** From level 3 up, the AI knows about 140 common openings (Ruy Lopez, Sicilian, Queen's Gambit, King's Indian, London System and so on, `native/openings.txt`). While the game follows one it plays the book move at once, choosing at random where the book has several, so it opens sensibly and differently each game. Positions are recognised whatever order the moves came in. The opening's name is shown in the window title (in the terminal version, with `moves`). To add an opening, add a line to `native/openings.txt` and run `python make_book.py`. Game Review doesn't use the book: it always works the moves out.

**The dial.** Six levels, each with a measured rating:

| Level | Rating (about) | How it is held to that strength | Measured |
|---|---|---|---|
| 1 Beginner | 800 | looks at 400 positions a move, picks loosely among near-equal moves | below what the rated opponent can go: a rough figure |
| 2 Casual | 1100 | 620 positions | 1040 and 1200 for settings either side of it |
| 3 Improver | 1400 | 1,500 positions | 1426 ± 75 over 96 games |
| 4 Club | 1650 | 10,000 positions | 1672 ± 85 over 72 games |
| 5 Strong | 1800 | 35,000 positions | 1795 ± 86 over 72 games |
| 6 Expert | 1950 | one second a move, no limit on positions | 1965 ± 89 over 72 games |

Levels 1–5 are limited by how many positions the engine may look at, not by time, so they play the same on a fast computer, a slow one and in the browser, and they answer at once. Levels 3 and up also know the opening book. (The dial used to have ten levels, but the top five were within about 130 points of each other and there was a jump of several hundred in the middle. Games saved then continue at the nearest of today's levels.)

**Speed.** About 1.2 million positions a second on one core of an ordinary Linux machine (`python bench_ai.py speed`), which takes it 9–11 half-moves deep in a second. In the browser (WebAssembly) it reaches about 950,000 a second. Two things got it there:

| Version | Positions per second | Depth in 1 second |
|---|---|---|
| The original Python AI (removed) | about 22,000 | 3 |
| C++ search on the engine's ordinary interface | about 250,000 | 6–9 |
| C++ search on the engine's fast interface (now) | about 1,200,000 | 9–11 |

The fast interface is a small addition to the engine for the search: it hands out candidate moves without checking each one first (`pseudoMoves`), makes a move and takes it straight back if it leaves the king in check (`tryMove`), and can pass the turn (`passMove`). The engine's perft tests run through both interfaces and must count the same positions.

**Strength over time.** The search after the fast interface beat the one before it 22.5–1.5 over 24 games at 0.2 seconds a move. Before it was removed, the Python AI on its Hard setting (3 half-moves deep) lost 0–10 to the first C++ search at one second a move.

**Rating.** Measured, not guessed: about **1950 Elo** at one second a move (the top level), and about 1870 at a tenth of a second.

| Thinking time per move | Games | Estimated rating |
|---|---|---|
| 0.1 seconds | 240 | 1870 ± 52 |
| 1 second (level 6) | 72 | 1965 ± 89 |

How: `python bench_elo.py` plays the engine (or one level's settings) against a rated opponent, from book openings with colours swapped, and works out the rating that best explains the results. The opponent was Stockfish 11 with its strength capped to 1600, 1800, 2000 and 2200 in turn (its `UCI_Elo` setting). At one second a move the engine scored 18–6 against 1800, 12.5–11.5 against 2000 and 2.5–21.5 against 2200. Stockfish is used here only as a ruler on the test machine; it is not in this project and the AI uses none of it. Read the number as "a strong club player", not to the last point: the ruler's ratings were calibrated at slower time limits than these quick games, and the ± is the statistical margin only.

**UCI.** `python build_engine.py --uci` builds the engine as a UCI program (`native/build/chess_uci`), the standard interface between chess programs. With it the engine can be added to any chess GUI (Arena, Cute Chess, ...) and played against other engines; that is also how the rating above was measured.

## Run Tests
```
pip install pygame pytest
python -m pytest tests/ -v      # the game (compiles the engine first if needed)
make -C engine test             # the engine's own tests
```
The tests need a C++ compiler, because the engine is the rules. They include playing random games and checking the game's board against the engine after every move, and the engine's move counts (perft) against known values.

The website has two more checks, which the **Web version** workflow runs on every change: `node native/web/selftest.js build_web/site` runs the WebAssembly engine in Node, and `node web/browser_test.js build_web/site` plays the web version in a real browser (menu and dial, a game against the AI with a clock, saved games, promotion, Game Review, sound, a phone-sized touch screen).
