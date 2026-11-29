# Chess
Full feature Chess (En Passant, Check/Draw Detection, Castling, Legal Moves Only, Threefold Repetition and Fifty Moves Rule) with AI opponent.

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

In the menu, click **Play as White** to switch to Black — the AI then plays White and moves first.

## Controls
- **Left click** — select piece / move
- **Promotion** — when a pawn reaches the last rank, pick a queen, knight, rook or bishop from the strip that drops down (click elsewhere to cancel)
- **Right click** — deselect
- **← arrow** — undo move (in AI mode, undoes your move and the AI's reply)
- **→ arrow** — redo move
- **Q** — return to menu

The window title shows the latest moves. In the terminal version, type moves like `e2e4` (add a letter to promote, e.g. `e7e8n` for a knight), or `undo`, `redo`, `moves` (show the game so far), `quit`.

## Run Tests
```
python -m pytest tests/ -v
```
