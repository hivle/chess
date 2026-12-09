#!/usr/bin/env python3
"""Compile the C++ chess engine (engine/ + native/) into a shared library that
the game loads with ctypes:

    python build_engine.py          # -> native/build/libchessengine.so (.dylib on Mac, chessengine.dll on Windows)
    python build_engine.py --check  # also load it and run a quick self-test
    python build_engine.py --uci    # also build native/build/chess_uci, the engine as a
                                    # UCI program for chess GUIs and engine-vs-engine matches

Needs a C++17 compiler: g++ or clang++ (on Windows, MinGW-w64 g++, e.g. from MSYS2).
Set the CXX environment variable to choose one. The game needs this library;
it runs this build by itself the first time if the library isn't there.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, 'native', 'build')
SOURCES = ['engine/chess.cc', 'engine/posn.cc', 'native/chess_capi.cc', 'native/search.cc', 'native/book.cc']


def library_name() -> str:
    if sys.platform == 'win32':
        return 'chessengine.dll'
    if sys.platform == 'darwin':
        return 'libchessengine.dylib'
    return 'libchessengine.so'


def find_compiler() -> str:
    for name in filter(None, [os.environ.get('CXX'), 'g++', 'clang++', 'c++']):
        path = shutil.which(name)
        if path:
            return path
    sys.exit("no C++ compiler found (tried $CXX, g++, clang++, c++)")


def build(quiet: bool = False) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, library_name())
    cmd = [find_compiler(), '-std=c++17', '-O2', '-Wall', '-Wextra', '-Wshadow',
           '-shared', '-fvisibility=hidden']
    if sys.platform == 'win32':
        # Put the C++ runtime inside the DLL, so it loads on a PC without MinGW
        cmd += ['-static', '-static-libgcc', '-static-libstdc++']
    else:
        cmd += ['-fPIC']
    if os.environ.get('WERROR'):
        cmd.append('-Werror')
    cmd += [os.path.join(HERE, s) for s in SOURCES] + ['-o', out]
    if not quiet:
        print(' '.join(cmd))
    subprocess.run(cmd, check=True)
    if not quiet:
        print(f"Built {out}")
    return out


def uci_name() -> str:
    return 'chess_uci.exe' if sys.platform == 'win32' else 'chess_uci'


def build_uci() -> str:
    """Build the engine as a UCI program (native/uci.cc): it plugs into chess
    GUIs and plays other engines. The game itself doesn't need it."""
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, uci_name())
    cmd = [find_compiler(), '-std=c++17', '-O2', '-Wall', '-Wextra', '-Wshadow', '-pthread']
    if sys.platform == 'win32':
        cmd += ['-static', '-static-libgcc', '-static-libstdc++']
    if os.environ.get('WERROR'):
        cmd.append('-Werror')
    cmd += [os.path.join(HERE, s) for s in SOURCES + ['native/uci.cc']] + ['-o', out]
    print(' '.join(cmd))
    subprocess.run(cmd, check=True)
    print(f"Built {out}")
    return out


def check_uci(path: str):
    """Ask the UCI program for a move from the starting position."""
    reply = subprocess.run([path], input="uci\nisready\nposition startpos moves e2e4\ngo depth 4\nquit\n",
                           capture_output=True, text=True, timeout=60, check=True).stdout
    assert 'uciok' in reply and 'readyok' in reply, reply
    best = [line for line in reply.splitlines() if line.startswith('bestmove ')]
    assert best and len(best[0].split()[1]) == 4, reply
    print(f"UCI self-test OK: 1. e4, {best[0]}")


def check():
    """Load the library and make sure it plays chess."""
    sys.path.insert(0, HERE)
    import engine_native
    lib = engine_native.load()
    if lib is None:
        sys.exit(f"Built the library but couldn't load it: {engine_native.load_error()}")
    game = engine_native.Game()
    nodes = game.perft(4)
    assert nodes == 197281, f"perft(4) from the start should be 197281, got {nodes}"
    move = game.search(max_depth=4)
    assert move.found, "the search found no move from the starting position"
    print(f"Self-test OK: perft(4) = {nodes}, search depth {move.depth} -> "
          f"{engine_native.square_name(move.start)}{engine_native.square_name(move.end)}")


if __name__ == '__main__':
    build()
    if '--check' in sys.argv:
        check()
    if '--uci' in sys.argv:
        program = build_uci()
        if '--check' in sys.argv:
            check_uci(program)
