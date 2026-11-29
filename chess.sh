#!/usr/bin/env bash
# Double-click (or run ./chess.sh) to play Chess on macOS or Linux.
# Needs Python 3; installs pygame the first time.
# Linux: ./chess.sh --install adds Chess to your applications menu.
cd "$(dirname "$0")" || exit 1
HERE="$(pwd)"
export PYGAME_HIDE_SUPPORT_PROMPT=1  # no "Hello from pygame" line

pause_exit() { read -r -n 1 -s -p "Press any key to close..."; echo; exit 1; }

if [ "$1" = "--install" ]; then
    mkdir -p "$HOME/.local/share/applications"
    cat > "$HOME/.local/share/applications/chess.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Chess
Comment=Chess with an AI opponent
Exec="$HERE/chess.sh"
Icon=$HERE/style/icon.png
Terminal=false
Categories=Game;BoardGame;
DESKTOP
    echo "Added Chess to your applications menu."
    exit 0
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 isn't installed. Get it from https://www.python.org/downloads/"
    echo "(Linux: sudo apt install python3), or download the ready-made app - see README.md."
    pause_exit
fi

# Use pygame if it's already installed; otherwise set up a private copy in .venv
# (newer systems block installing into the system Python)
PY=python3
if ! python3 -c "import pygame" 2>/dev/null; then
    if [ ! -x .venv/bin/python ] || ! .venv/bin/python -c "import pygame" 2>/dev/null; then
        echo "First run: installing pygame (one time only)..."
        if ! python3 -m venv .venv || ! .venv/bin/python -m pip install pygame; then
            echo "Couldn't install pygame automatically."
            echo "On Ubuntu/Debian try:  sudo apt install python3-pygame"
            pause_exit
        fi
    fi
    PY=.venv/bin/python
fi

exec "$PY" play.py
