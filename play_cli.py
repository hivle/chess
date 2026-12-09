#!/usr/bin/env python3
"""Play chess in the terminal — no pygame required."""

import os
import sys
import game
from game import Board
import ai
from ai import best_move, accepts_draw
from review import review_moves, accuracy, summary, eval_text
import savegames as sg

HERE = os.path.dirname(os.path.abspath(__file__))
HELP = """Commands:
  e2e4      make a move (add a letter to promote, e.g. e7e8n; queen if left out)
  undo      take back a move (in AI mode, your move and the AI's reply)
  redo      replay an undone move
  moves     show the game so far
  review    grade every move so far (Best ... Blunder) and show accuracy
  resign    give up the game
  draw      offer a draw
  save      save this game to your saved games (save myfile.pgn: export a copy)
  saves     list your saved games with the date and time they were saved
  load 3    continue saved game number 3 from the list (or: load myfile.pgn)
  delete 3  delete saved game number 3
  help      show this list
  quit      leave"""


def gameOverReason(board: Board) -> str | None:
    """Text describing how the game ended, or None if it's still going."""
    toMove = board.state["whiteTurn"]
    if board.isMate(toMove):
        return f"Checkmate! {'Black' if toMove else 'White'} wins!"
    if board.isDraw(toMove):
        if board.state["repeatedMoves"] >= 100:
            return "Draw by the fifty-move rule."
        if board.gameDraw:
            return "Draw by threefold repetition."
        if board.insufficientMaterial():
            return "Draw: neither side can checkmate."
        return "Stalemate - it's a draw."
    return None


def printSaves(saves):
    """Numbered list of saved games, newest first."""
    if not saves:
        print("  No saved games yet - type save during a game.")
        return
    for n, s in enumerate(saves, 1):
        print(f"  {n:>2}. {s.saved:%d %b %Y %H:%M}   {s.describe():40}  {s.resultText()}")


def printReview(board: Board):
    """Grade every move of the game so far, like chess.com's Game Review."""
    moves = [(s, e, p) for s, e, _, p in board.moveLog]
    if not moves:
        print("  No moves to review yet.")
        return
    print(f"  Reviewing {len(moves)} moves...")
    reviews = review_moves(moves, on_progress=lambda done, total, r:
                           print(f"\r  {done}/{total}", end='', flush=True))
    print("\r" + " " * 20 + "\r", end='')
    marks = {"Best": "", "Excellent": "!", "Good": "", "Inaccuracy": "?!", "Mistake": "?", "Blunder": "??"}
    for r in reviews:
        num = f"{r.ply // 2 + 1}." if r.white else f"{r.ply // 2 + 1}..."
        better = "" if r.label == "Best" else f"   best was {r.bestSan}"
        print(f"  {num:5} {r.san + marks[r.label]:9} {r.label:11} eval {eval_text(r.evalAfter):>6}{better}")
    print()
    print(f"  {'':12}{'White':>7}{'Black':>7}")
    acc = [accuracy(reviews, side) for side in (True, False)]
    print(f"  {'Accuracy':12}" + ''.join(f"{('-' if a is None else round(a)):>7}" for a in acc))
    for label, (w, b) in summary(reviews).items():
        print(f"  {label:12}{w:>7}{b:>7}")


def main():
    if not game.engine.available():
        sys.exit(game.engine.load_error())
    print("=== Chess CLI ===")
    print(HELP + "\n")

    print("1) 2 Player")
    print("2) Play the AI")
    choice = input("Select mode [1-2]: ").strip()
    level = ai.DEFAULT_LEVEL   # the AI's difficulty on the dial
    ai_depth = 0               # 0 = no AI; otherwise 1-3 = an Easy / Medium / Hard level
    humanWhite = True
    if choice == '2':
        for n in range(ai.MIN_LEVEL, ai.MAX_LEVEL + 1):
            print(f"  {n}) {ai.level_name(n)}, about {ai.level_elo(n)} Elo")
        answer = input(f"AI level, {ai.MIN_LEVEL} to {ai.MAX_LEVEL} [{level}]: ").strip()
        if answer.isdigit():
            level = max(ai.MIN_LEVEL, min(ai.MAX_LEVEL, int(answer)))
        ai_depth = ai.LEVELS[level]['tier']
        print(f"  Level {level} ({ai.level_name(level)}, about {ai.level_elo(level)} Elo)")
        humanWhite = input("Play as (w)hite or (b)lack? [w]: ").strip().lower() != 'b'

    board = Board()
    saveFile = None  # this game's file in the saved games, once saved
    ended = None  # set to (message, PGN result) when the game ends without mate on the board

    def names():
        if ai_depth == 0:
            return "White", "Black"
        computer = f"Computer (level {level})"
        return ("Player", computer) if humanWhite else (computer, "Player")

    while True:
        print(board.boardText(whiteView=humanWhite))
        toMove = board.state["whiteTurn"]
        turn = "White" if toMove else "Black"
        over = ended[0] if ended else gameOverReason(board)

        if over:
            print(f"  {over}  (undo, save, moves or quit)")
        elif board.inCheck(toMove):
            print(f"  {turn} is in check!")

        # AI turn
        if not over and ai_depth > 0 and toMove != humanWhite:
            print(f"  {turn} (AI) is thinking...")
            move = best_move(board, level=level)
            if move is None:
                continue  # no legal move: the game-over check above reports it
            promotion = getattr(move, 'promotion', 'Q')
            print(f"  AI plays: {board.notation(move[0], move[1], promotion)}")
            board.move(move[0], move[1], promotion=promotion)
            continue

        words = input(f"  {turn} > ").strip().split()
        if not words:
            continue
        cmd, arg = words[0].lower(), (words[1] if len(words) > 1 else None)
        ai_turn = lambda: ai_depth > 0 and board.state["whiteTurn"] != humanWhite

        if cmd == "quit":
            break
        elif cmd == "help":
            print(HELP)
        elif cmd == "moves":
            print("  " + (board.moveText() or "No moves yet."))
            if ai.opening_name(board):
                print("  Opening: " + ai.opening_name(board))
        elif cmd == "review":
            printReview(board)
        elif cmd == "undo":
            # In AI mode, undo the AI's reply too so it's your turn again
            if not board.back():
                print("  Nothing to undo.")
            elif ai_turn():
                board.back()
            ended = None
        elif cmd == "redo":
            if not board.forward():
                print("  Nothing to redo.")
            elif ai_turn():
                board.forward()  # replay the AI's reply too, if it was undone
            ended = None
        elif cmd == "save":
            result = ended[1] if ended else None
            try:
                if arg:  # export a copy to a file of your choice
                    with open(arg, 'w', encoding='utf-8') as f:
                        f.write(board.toPGN(result, *names()))
                    print(f"  Exported to {arg}")
                else:
                    saveFile = sg.save_game(HERE, board, saveFile, result, *names(),
                                            mode=ai_depth, playerWhite=humanWhite, level=level)
                    print("  Saved. Type saves to see your saved games.")
            except OSError as e:
                print(f"  Couldn't save: {e.strerror}")
        elif cmd == "saves":
            printSaves(sg.list_saves(HERE))
        elif cmd in ("load", "delete"):
            saves = sg.list_saves(HERE)
            if arg is None:
                printSaves(saves)
                print(f"  Type {cmd} and a number, e.g. {cmd} 1")
                continue
            if arg.isdigit():
                n = int(arg)
                if not 1 <= n <= len(saves):
                    print(f"  There's no saved game {n}. Type saves to see the list.")
                    continue
                info = saves[n - 1]
            elif cmd == "load" and os.path.exists(arg):
                info = sg.read_info(arg)
            else:
                print(f"  Can't find {arg!r}.")
                continue
            if cmd == "delete":
                if input(f"  Delete the game from {info.saved:%d %b %Y %H:%M}? (y/n): ").strip().lower() == 'y':
                    sg.delete_save(info.path)
                    if saveFile == info.path:
                        saveFile = None
                    print("  Deleted.")
                continue
            try:
                board, info = sg.load_game(info.path)
            except (OSError, ValueError) as e:
                print(f"  Couldn't load: {e}")
                continue
            ai_depth, humanWhite = info.mode, info.playerWhite
            if ai_depth:
                level = info.level or ai.LEVEL_FOR_DEPTH[ai_depth]
            saveFile = info.path if info.path.startswith(sg.folder(HERE)) else None
            ended = None
            result = board.loadedResult
            if result in ('1-0', '0-1', '1/2-1/2') and board.result() == '*':
                ended = (f"Game over ({result}) - the saved game ended this way.", result)
            print(f"  Loaded: {info.describe()} ({sg.MODES[ai_depth]})")
        elif over:
            print("  The game is over - undo, save, moves or quit.")
        elif cmd == "resign":
            if input("  Really resign? (y/n): ").strip().lower() == 'y':
                loser = humanWhite if ai_depth > 0 else toMove
                ended = (f"{'White' if loser else 'Black'} resigns. "
                         f"{'Black' if loser else 'White'} wins!", '0-1' if loser else '1-0')
        elif cmd == "draw":
            if ai_depth == 0:
                if input(f"  {'Black' if toMove else 'White'}, accept the draw? (y/n): ").strip().lower() == 'y':
                    ended = ("Draw by agreement.", '1/2-1/2')
                else:
                    print("  Draw declined.")
            elif accepts_draw(board, ai_is_white=not humanWhite):
                ended = ("The AI accepts. Draw by agreement.", '1/2-1/2')
            else:
                print("  The AI declines the draw.")
        else:
            if len(cmd) not in (4, 5) or (len(cmd) == 5 and cmd[4] not in 'qrbn'):
                print("  Invalid. Use a move like e2e4 (or e7e8n), or type help")
                continue
            promotion = cmd[4] if len(cmd) == 5 else 'q'
            if not board.move(cmd[:2], cmd[2:4], promotion=promotion):
                print("  Illegal move, try again.")


if __name__ == "__main__":
    main()
