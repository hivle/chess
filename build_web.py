#!/usr/bin/env python3
"""Build the web version of Chess with pygbag (pygame running in the browser).

    pip install pygbag
    python build_web.py           # build into build_web/chess/build/web
    python build_web.py --serve   # build, then play it at http://localhost:8000

The output folder is a complete website: upload it anywhere that hosts
static files (GitHub Pages does this automatically, see
.github/workflows/web.yml). build/web.zip is the same thing packed for itch.io.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'build_web', 'chess')
CODE = ['play.py', 'game.py', 'ai.py', 'review.py', 'savegames.py']
ASSETS = ['style', 'Fonts']

# pygbag starts the app from main.py, and needs the loop to be async
MAIN = '''# Entry point for the web version: pygbag runs this file in the browser.
import asyncio
import play

asyncio.run(play.main_async())
'''


def stage():
    """Copy just what the game needs into a clean folder for pygbag."""
    shutil.rmtree(os.path.dirname(OUT), ignore_errors=True)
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
    print(f"\nWeb version: {os.path.join(OUT, 'build', 'web')}")


if __name__ == '__main__':
    build(serve='--serve' in sys.argv)
