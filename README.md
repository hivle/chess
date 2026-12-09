# Chess
Full-featured chess with an AI opponent: legal moves only, castling, en passant, promotion to any piece, check/checkmate, and every draw rule (stalemate, threefold repetition, fifty-move rule, insufficient material). Games save and load as standard PGN files that other chess programs can open.

| Playing the AI | Title screen |
|---|---|
| ![Game against the AI: selected bishop with its moves in green and a capture in red](screenshots/0.png) | ![Title screen with a demo game in the background](screenshots/menu.png) |

| Game Review | Review summary |
|---|---|
| ![Game Review marking a blunder, with an arrow showing the better move](screenshots/review.png) | ![Game Review summary with accuracy and move grades](screenshots/review_summary.png) |

## Play in your browser
**https://hivle.github.io/chess/** — no download. The same pygame game runs in the browser using [pygbag](https://pygame-web.github.io/). The first visit downloads about 10–20 MB; after that it loads faster.

Differences from the desktop version: the AI and Game Review think between frames instead of in the background, so the AI may pause a second or two on Hard; saved games are kept in your browser; and there's no Quit button (just close the tab).

To build the web version yourself: `pip install pygbag`, then `python build_web.py --serve` and open http://localhost:8000. `build_web/web.zip` is ready to upload to itch.io.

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
python play.py        # window version
python play_cli.py    # terminal version (no pygame needed)
```

Both can be started from any folder.

### Build the app yourself
```
pip install pyinstaller pygame pillow
pyinstaller chess.spec --noconfirm
```
The app appears in `dist/`. PyInstaller builds for the system it runs on, so build on Windows for the `.exe`, on a Mac for the `.app`.

## Menu
The AI plays a demo game against itself in the background. The game modes are in the lower right; the two settings in the lower left:
- **Play as White / Black** — click to switch sides. As Black, the AI plays White and moves first.
- **Clock: off / 5 min / 10 min** — click to change the time per side.
- **Flip board: off / on** — in a 2 Player game, turn the board after every move so whoever is to move sits at the bottom. Press **F** during a game to switch it.
- **2 Player**, **AI Easy / Medium / Hard** — start a game.
- **Saved Games** — your saved games (see below).

## Saved games
Press **S** (or **Save**) during a game to save it. Each game gets its own save; saving the same game again updates it.

**Saved Games** (in the menu, or **L** / **Load** during a game) lists them newest first, with the date and time saved, who played (e.g. *Player vs Computer Hard*), how many moves, and the result or *In progress*. Pick one, then:
- **Continue** — carry on where you left off, with the same AI level, side and clock times
- **Review** — open it in Game Review
- **Delete** — press twice to confirm

Use the mouse, or **↑ / ↓**, **Enter** to continue, **Delete** to delete and **Esc** to go back.

Saves are ordinary PGN files in a `saved_games` folder (next to the game, next to `Chess.exe`, or in Documents for the Mac app), so other chess programs can open them too.

## Game Review
Like chess.com's Game Review: after a game ends, click **Review** (or pick **Review Saved Game** in the menu). The AI grades every move as **Best**, **Excellent**, **Good**, **Inaccuracy**, **Mistake** or **Blunder** by how much winning chance it gave away, and works out each player's accuracy.

- The start position shows a summary: accuracy and how many moves of each grade each player made.
- Step through the game with **← / →**, jump with **Home / End**, or press **Space** to play it back automatically.
- Each move gets a coloured badge; when you didn't play the best move, a green arrow shows what the AI would have played.
- The strip along the top of the bottom bar shows who's winning.

The analysis runs in the background (about 10 seconds for a 40-move game), so you can start stepping through straight away. It searches as deep as the Medium AI, so it reliably catches blunders and missed tactics, but it isn't a grandmaster. In the terminal version, type `review`.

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

## The AI
Minimax search with alpha-beta pruning, plus a capture search past its depth so it doesn't walk into recaptures. It judges positions by material, piece placement, pawn structure (doubled, isolated and passed pawns) and king safety, knows when a repetition or the fifty-move rule would draw, and picks randomly between equally good moves so games vary.

## Run Tests
```
pip install pygame pytest
python -m pytest tests/ -v
```
