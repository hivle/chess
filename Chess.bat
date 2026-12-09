@echo off
rem Double-click to play Chess on Windows.
rem Needs Python 3 from python.org and a C++ compiler; installs pygame and
rem builds the chess engine the first time. (Chess.exe needs none of this.)
cd /d "%~dp0"
set PYGAME_HIDE_SUPPORT_PROMPT=1

set PY=
set PYW=
where py >nul 2>nul && (set PY=py& set PYW=pyw)
if not defined PY where python >nul 2>nul && (set PY=python& set PYW=pythonw)
if not defined PY (
    echo Python isn't installed.
    echo Get it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^),
    echo or download the ready-made Chess.exe instead - see README.md.
    pause
    exit /b 1
)

%PY% -c "import pygame" 2>nul
if errorlevel 1 (
    echo First run: installing pygame...
    %PY% -m pip install pygame
    if errorlevel 1 (
        echo Couldn't install pygame - see the message above.
        pause
        exit /b 1
    )
)

rem The game's C++ engine: compiled here the first time (needs a C++ compiler)
%PY% -c "import engine_native, sys; sys.exit(0 if engine_native.available() else print(engine_native.load_error()) or 1)"
if errorlevel 1 (
    pause
    exit /b 1
)

rem pythonw/pyw runs without leaving a console window open
start "" %PYW% play.py
