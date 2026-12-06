#!/usr/bin/env python3
"""Build the web version of Chess with pygbag (pygame running in the browser).

    pip install pygbag
    python build_web.py           # build into build_web/site
    python build_web.py --serve   # build, then play it at http://localhost:8000

build_web/site is a complete website: upload it anywhere that hosts static
files (GitHub Pages does this automatically, see .github/workflows/web.yml).
build_web/web.zip is the same thing packed for itch.io.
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
CODE = ['play.py', 'game.py', 'ai.py', 'review.py', 'savegames.py']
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
    shutil.copytree(os.path.join(OUT, 'build', 'web'), os.path.join(BUILD, 'site'))
    shutil.copy(os.path.join(OUT, 'build', 'web.zip'), os.path.join(BUILD, 'web.zip'))
    print(f"\nWeb version: {os.path.join(BUILD, 'site')}")


if __name__ == '__main__':
    build(serve='--serve' in sys.argv)
