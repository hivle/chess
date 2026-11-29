#!/usr/bin/env python3
"""Play chess in the terminal — no pygame required."""

from game import Board
from ai import best_move


def main():
    print("=== Chess CLI ===")
    print("Enter moves as: e2e4 (promote with a 5th letter, e.g. e7e8n; queen if left out)")
    print("Commands: undo, redo, moves, quit\n")

    # Choose mode
    print("1) 2 Player")
    print("2) AI Easy")
    print("3) AI Medium")
    print("4) AI Hard")
    choice = input("Select mode [1-4]: ").strip()
    ai_depth = {'2': 1, '3': 2, '4': 3}.get(choice, 0)
    humanWhite = True
    if ai_depth > 0:
        humanWhite = input("Play as (w)hite or (b)lack? [w]: ").strip().lower() != 'b'

    board = Board()

    while True:
        print(board.boardText(whiteView=humanWhite))
        turn = "White" if board.state["whiteTurn"] else "Black"

        if board.isMate(board.state["whiteTurn"]):
            winner = "Black" if board.state["whiteTurn"] else "White"
            print(f"Checkmate! {winner} wins!")
            break
        if board.isDraw(board.state["whiteTurn"]):
            print("Draw!")
            break

        if board.inCheck(board.state["whiteTurn"]):
            print(f"  {turn} is in check!")

        # AI turn
        if ai_depth > 0 and board.state["whiteTurn"] != humanWhite:
            print(f"  {turn} (AI) is thinking...")
            move = best_move(board, ai_depth)
            if move is None:
                print("AI has no moves.")
                break
            print(f"  AI plays: {board.notation(move[0], move[1])}")
            board.move(move[0], move[1])
            continue

        # Human turn
        cmd = input(f"  {turn} move: ").strip().lower()
        if cmd == "quit":
            break
        ai_turn = lambda: ai_depth > 0 and board.state["whiteTurn"] != humanWhite
        if cmd == "undo":
            # In AI mode, undo the AI's reply too so it's your turn again
            if not board.back():
                print("  Nothing to undo.")
            elif ai_turn():
                board.back()
            continue
        if cmd == "redo":
            if not board.forward():
                print("  Nothing to redo.")
            elif ai_turn():
                board.forward()  # replay the AI's reply too, if it was undone
            continue
        if cmd == "moves":
            print("  " + (board.moveText() or "No moves yet."))
            continue
        if len(cmd) not in (4, 5) or (len(cmd) == 5 and cmd[4] not in 'qrbn'):
            print("  Invalid. Use format like e2e4 (or e7e8n to promote to a knight)")
            continue

        start, end = cmd[:2], cmd[2:4]
        promotion = cmd[4] if len(cmd) == 5 else 'q'
        if not board.move(start, end, promotion=promotion):
            print("  Illegal move, try again.")


if __name__ == "__main__":
    main()
