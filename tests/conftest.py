"""Shared test setup.

The whole suite runs against one rules backend, chosen with the CHESS_BACKEND
environment variable: 'python' (pure-Python rules and AI) or 'native' (the C++
engine; build it first with `python build_engine.py`). Unset means: native if
the library is built, otherwise python. CI runs the suite once with each.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import game  # noqa: E402  (raises here if CHESS_BACKEND=native but the library is missing)


def pytest_report_header(config):
    note = ''
    if game.backend() == 'python' and game.engine_native is not None and not game.engine_native.available():
        note = f" ({game.engine_native.load_error()})"
    return f"chess rules backend: {game.backend()}{note}"
