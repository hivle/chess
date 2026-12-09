#!/usr/bin/env python3
"""Build the web version of Chess with pygbag (pygame running in the browser).

    pip install pygbag
    python build_web.py           # build into build_web/site
    python build_web.py --serve   # build, then play it at http://localhost:8000

build_web/site is a complete website: upload it anywhere that hosts static
files (GitHub Pages does this automatically, see .github/workflows/web.yml).
build_web/web.zip is the same thing packed for itch.io.

If Emscripten's em++ is installed, the C++ engine (engine/ + native/) is also
compiled to WebAssembly and added to the site: it decides the rules and, in a
Web Worker, plays the AI's moves. The same build adds the lite version
(lite/, plain JavaScript on that engine) as <site>/lite/.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, 'build_web')


def version() -> str:
    """Short id of this build (the git commit), used in the game file's name.
    pygbag names the game package after its folder (chess_<version>.apk), so
    every update gets a new file name and browsers can't keep running a
    cached old copy after the site changes."""
    sha = os.environ.get('GITHUB_SHA')
    if not sha:
        try:
            sha = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=HERE, capture_output=True,
                                 text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            import time
            sha = str(int(time.time()))
    return sha[:7]


OUT = os.path.join(BUILD, f'chess_{version()}')
CODE = ['play.py', 'ui_common.py', 'ui_menu.py', 'ui_saves.py', 'ui_review.py',
        'game.py', 'ai.py', 'review.py', 'savegames.py', 'engine_web.py']
ENGINE_SOURCES = ['engine/chess.cc', 'engine/posn.cc', 'native/chess_capi.cc', 'native/search.cc']
ENGINE_WEB = os.path.join(HERE, 'native', 'web')
ASSETS = ['style', 'Fonts']

# pygbag starts the app from main.py, and needs the loop to be async
MAIN = '''# Entry point for the web version: pygbag runs this file in the browser.
import asyncio

# pygbag only downloads the libraries it sees imported HERE, in main.py:
# without this line pygame is never loaded in the browser ("cannot import
# name 'display' from 'pygame' (unknown location)").
import pygame

import play

asyncio.run(play.main_async())
'''


def stage():
    """Copy just what the game needs into a clean folder for pygbag."""
    shutil.rmtree(BUILD, ignore_errors=True)
    os.makedirs(OUT)
    for name in CODE:
        shutil.copy(os.path.join(HERE, name), OUT)
    for name in ASSETS:
        shutil.copytree(os.path.join(HERE, name), os.path.join(OUT, name))
    with open(os.path.join(OUT, 'main.py'), 'w') as f:
        f.write(MAIN)


def build(serve: bool = False):
    stage()
    cmd = [sys.executable, '-m', 'pygbag',
           '--title', 'Chess',
           '--width', '600', '--height', '637',
           '--ume_block', '0',   # no "click to start": the game has no sound
           '--no_opt',           # keep the images exactly as they are
           '--archive']          # also make build/web.zip for itch.io
    if not serve:
        cmd.append('--build')
    subprocess.run(cmd + [OUT], check=True)
    # Copy the results to fixed places, whatever this build's version is
    site = os.path.join(BUILD, 'site')
    shutil.copytree(os.path.join(OUT, 'build', 'web'), site)
    if build_engine_wasm(site):
        # web.zip was packed before the engine existed: pack the finished site again
        shutil.make_archive(os.path.join(BUILD, 'web'), 'zip', site)
    else:
        shutil.copy(os.path.join(OUT, 'build', 'web.zip'), os.path.join(BUILD, 'web.zip'))
    print(f"\nWeb version: {site}")


def build_engine_wasm(site: str) -> bool:
    """Compile the C++ engine to WebAssembly and wire it into the page in
    `site`. Returns False (site untouched) when Emscripten isn't installed."""
    emxx = shutil.which('em++')
    if not emxx:
        print("em++ (Emscripten) not found: the web version will use the Python AI.")
        return False
    v = version()
    # Every file carries the build's version in its name, like the game package,
    # so a browser can't mix a cached old engine with a new page.
    engine_js = f'chess_engine_{v}.js'
    cmd = [emxx, '-std=c++17', '-O2',
           '-fexceptions',                       # the engine's FEN reader uses try/catch
           *[os.path.join(HERE, s) for s in ENGINE_SOURCES],
           '-o', os.path.join(site, engine_js),
           '-sENVIRONMENT=web,worker', '-sMODULARIZE=1', '-sEXPORT_NAME=createChessEngine',
           '-sALLOW_MEMORY_GROWTH=1',            # the search's table is 16 MB
           '-sEXPORTED_FUNCTIONS=_malloc,_free',  # plus every CE_API function (EMSCRIPTEN_KEEPALIVE)
           '-sEXPORTED_RUNTIME_METHODS=HEAP32,HEAPU32,stringToUTF8,UTF8ToString,lengthBytesUTF8']
    print(' '.join(cmd))
    subprocess.run(cmd, check=True)

    names = {'chess_engine.js': engine_js,
             'chess_engine_api.js': f'chess_engine_api_{v}.js',
             'chess_engine_worker.js': f'chess_engine_worker_{v}.js',
             'chess_engine_bridge.js': f'chess_engine_bridge_{v}.js'}
    for source in ('chess_engine_api.js', 'chess_engine_worker.js', 'chess_engine_bridge.js'):
        with open(os.path.join(ENGINE_WEB, source)) as f:
            text = f.read()
        for plain, versioned in names.items():
            text = text.replace(f"'{plain}'", f"'{versioned}'")
        with open(os.path.join(site, names[source]), 'w') as f:
            f.write(text)

    # Load the engine and its bridge before the page's own scripts start Python
    index = os.path.join(site, 'index.html')
    with open(index) as f:
        html = f.read()
    tag = ''.join(f'<script src="{names[name]}"></script>\n'
                  for name in ('chess_engine.js', 'chess_engine_api.js', 'chess_engine_bridge.js'))
    if '</head>' not in html:
        raise SystemExit("build_web.py: pygbag's page has no </head> to add the engine script to")
    with open(index, 'w') as f:
        f.write(html.replace('</head>', tag + '</head>', 1))
    print(f"Added the C++ engine (WebAssembly): {engine_js}")
    build_lite(site, names, v)
    return True


def build_lite(site: str, names: dict, v: str):
    """Add the lite version (lite/: plain HTML and JavaScript on the same
    engine, no Python or pygame to download) to the site as <site>/lite/."""
    import json
    import ai
    source, out = os.path.join(HERE, 'lite'), os.path.join(site, 'lite')
    os.makedirs(out)
    with open(os.path.join(source, 'index.html')) as f:
        html = f.read()
    for plain in ('chess_engine.js', 'chess_engine_api.js'):
        assert f'../{plain}"' in html, plain
        html = html.replace(f'../{plain}"', f'../{names[plain]}"')
    with open(os.path.join(out, 'index.html'), 'w') as f:
        f.write(html.replace('?v=dev', f'?v={v}'))
    for name in ('chess.js', 'style.css'):
        shutil.copy(os.path.join(source, name), out)
    shutil.copy(os.path.join(HERE, 'style', 'pixle', 'spritesheet.png'), out)
    # The same difficulty levels as the full game's dial
    config = {'worker': '../' + names['chess_engine_worker.js'], 'defaultLevel': ai.DEFAULT_LEVEL,
              'levels': {level: {'name': entry['name'], 'limits': entry['native']}
                         for level, entry in ai.LEVELS.items()}}
    with open(os.path.join(out, 'config.js'), 'w') as f:
        f.write('window.CHESS_LITE = ' + json.dumps(config) + ';\n')
    print("Added the lite version: lite/index.html")


if __name__ == '__main__':
    build(serve='--serve' in sys.argv)
