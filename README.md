# Chess
Full-featured chess with an AI opponent: legal moves only, castling, en passant, promotion to any piece, check/checkmate, and every draw rule (stalemate, threefold repetition, fifty-move rule, insufficient material). Games save and load as standard PGN files that other chess programs can open.

![game_play](screenshots/0.png "game_play")

## Install
```
pip install pygame pytest
```

## Play
**GUI** (requires pygame):
```
python play.py
```

**Terminal** (no dependencies):
```
python play_cli.py
```

Both can be started from any folder.

## Menu
- **Play as White / Black** — click to switch sides. As Black, the AI plays White and moves first.
- **Clock: off / 5 min / 10 min** — click to change the time per side.
- **2 Player**, **AI Easy / Medium / Hard** — start a game.

## Controls
- **Left click** — select piece / move
- **Promotion** — when a pawn reaches the last rank, pick a queen, knight, rook or bishop from the strip that drops down (click elsewhere to cancel)
- **Right click** — deselect
- **← / →** — undo / redo (in AI mode, your move and the AI's reply together; clocks rewind too)
- **R** — resign (press twice to confirm)
- **D** — offer a draw (the AI accepts only if it isn't doing better)
- **S / L** — save / load the game (`saved_game.pgn` in the game folder)
- **Q** — back to the menu

The buttons in the bar under the board do the same as R, D, S and L. The window can be resized, and its title shows the latest moves.

In the terminal version, type moves like `e2e4` (add a letter to promote, e.g. `e7e8n`), or `undo`, `redo`, `moves`, `resign`, `draw`, `save`, `load`, `help`, `quit`. `save` and `load` take an optional file name.

## The AI
Minimax search with alpha-beta pruning, plus a capture search past its depth so it doesn't walk into recaptures. It judges positions by material, piece placement, pawn structure (doubled, isolated and passed pawns) and king safety, knows when a repetition or the fifty-move rule would draw, and picks randomly between equally good moves so games vary.

## Run Tests
```
python -m pytest tests/ -v
```
