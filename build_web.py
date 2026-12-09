#!/usr/bin/env python3
"""Build the web version of Chess: the game on an HTML5 canvas (web/), with
the C++ engine compiled to WebAssembly.

    python build_web.py           # build into build_web/site
    python build_web.py --serve   # build, then play it at http://localhost:8000

Needs Emscripten's em++ to compile the engine (engine/ + native/):
https://emscripten.org/docs/getting_started/downloads.html

build_web/site is a complete website: upload it anywhere that hosts static
files (GitHub Pages does this automatically, see .github/workflows/web.yml).
build_web/web.zip is the same thing packed for itch.io.
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, 'build_web')
SITE = os.path.join(BUILD, 'site')
WEB = os.path.join(HERE, 'web')
ENGINE_WEB = os.path.join(HERE, 'native', 'web')
ENGINE_SOURCES = ['engine/chess.cc', 'engine/posn.cc', 'native/chess_capi.cc', 'native/search.cc', 'native/book.cc']
GAME_SCRIPTS = ['font_metrics.js', 'model.js', 'draw.js', 'app.js', 'screens.js']


def version() -> str:
    """Short id of this build (the git commit). It goes into every file name
    or address the page loads, so a browser can't keep running a cached old
    copy, or mix old and new files, after the site changes."""
    sha = os.environ.get('GITHUB_SHA')
    if not sha:
        try:
            sha = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=HERE, capture_output=True,
                                 text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            import time
            sha = str(int(time.time()))
    return sha[:7]


def build_engine_wasm(v: str) -> dict:
    """Compile the C++ engine to WebAssembly into the site. Returns the
    published name of each engine file."""
    names = {'chess_engine.js': f'chess_engine_{v}.js',
             'chess_engine_api.js': f'chess_engine_api_{v}.js',
             'chess_engine_worker.js': f'chess_engine_worker_{v}.js'}
    cmd = [shutil.which('em++'), '-std=c++17', '-O2',
           '-fexceptions',                       # the engine's FEN reader uses try/catch
           *[os.path.join(HERE, s) for s in ENGINE_SOURCES],
           '-o', os.path.join(SITE, names['chess_engine.js']),
           '-sENVIRONMENT=web,worker', '-sMODULARIZE=1', '-sEXPORT_NAME=createChessEngine',
           '-sALLOW_MEMORY_GROWTH=1',            # the search's table is 16 MB
           '-sEXPORTED_FUNCTIONS=_malloc,_free',  # plus every CE_API function (EMSCRIPTEN_KEEPALIVE)
           '-sEXPORTED_RUNTIME_METHODS=HEAP32,HEAPU32,stringToUTF8,UTF8ToString,lengthBytesUTF8']
    print(' '.join(cmd))
    subprocess.run(cmd, check=True)
    # The engine's JavaScript interface, and its Web Worker (which loads the other two)
    for source in ('chess_engine_api.js', 'chess_engine_worker.js'):
        with open(os.path.join(ENGINE_WEB, source)) as f:
            text = f.read()
        for plain, versioned in names.items():
            text = text.replace(f"'{plain}'", f"'{versioned}'")
        with open(os.path.join(SITE, names[source]), 'w') as f:
            f.write(text)
    return names


def build_game(v: str, names: dict):
    """Copy the game (web/), its font, pictures and sounds into the site."""
    import ai
    with open(os.path.join(WEB, 'index.html')) as f:
        html = f.read()
    for plain in ('chess_engine.js', 'chess_engine_api.js'):
        assert f'"{plain}"' in html, plain
        html = html.replace(f'"{plain}"', f'"{names[plain]}"')
    with open(os.path.join(SITE, 'index.html'), 'w') as f:
        f.write(html.replace('?v=dev', f'?v={v}'))
    for name in GAME_SCRIPTS:
        shutil.copy(os.path.join(WEB, name), SITE)
    shutil.copy(os.path.join(HERE, 'Fonts', 'ka1.ttf'), SITE)
    shutil.copy(os.path.join(HERE, 'style', 'pixle', 'spritesheet.png'), SITE)
    shutil.copy(os.path.join(HERE, 'style', 'icon.png'), os.path.join(SITE, 'favicon.png'))
    os.makedirs(os.path.join(SITE, 'sounds'))
    for name in os.listdir(os.path.join(HERE, 'sounds')):
        if name.endswith('.mp3'):   # browsers all play MP3; the desktop game uses the .ogg files
            shutil.copy(os.path.join(HERE, 'sounds', name), os.path.join(SITE, 'sounds'))
    # Settings the page needs: the difficulty levels are the desktop game's own (ai.py)
    config = {'version': v, 'worker': names['chess_engine_worker.js'],
              'font': f'ka1.ttf?v={v}', 'sprites': f'spritesheet.png?v={v}', 'sounds': 'sounds',
              'defaultLevel': ai.DEFAULT_LEVEL, 'levelForDepth': ai.LEVEL_FOR_DEPTH,
              'levelFromTen': ai.LEVEL_FROM_TEN,
              'levels': {level: {'name': entry['name'], 'elo': entry['elo'], 'tier': entry['tier'], 'limits': entry['limits']}
                         for level, entry in ai.LEVELS.items()}}
    with open(os.path.join(SITE, 'config.js'), 'w') as f:
        f.write('window.CHESS_CONFIG = ' + json.dumps(config) + ';\n')


def build(serve: bool = False):
    if not shutil.which('em++'):
        sys.exit("em++ (Emscripten) not found. The web version needs it to compile the chess engine:\n"
                 "https://emscripten.org/docs/getting_started/downloads.html")
    shutil.rmtree(BUILD, ignore_errors=True)
    os.makedirs(SITE)
    v = version()
    names = build_engine_wasm(v)
    build_game(v, names)
    shutil.make_archive(os.path.join(BUILD, 'web'), 'zip', SITE)   # the same thing packed for itch.io
    print(f"\nWeb version: {SITE}")
    if serve:
        import functools
        import http.server
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
        print("Play it at http://localhost:8000  (Ctrl+C stops)")
        try:
            http.server.ThreadingHTTPServer(('localhost', 8000), handler).serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    build(serve='--serve' in sys.argv)
