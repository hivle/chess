"""Shared test setup.

The game's rules and AI are the C++ engine, so the tests need its library.
It is compiled the first time it's needed (python build_engine.py does the
same by hand); that takes a C++ compiler.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import game  # noqa: E402


def pytest_report_header(config):
    engine = game.engine
    if engine.available():
        return f"chess engine: {engine.library_path()}"
    return f"chess engine: NOT AVAILABLE - {engine.load_error()}"
