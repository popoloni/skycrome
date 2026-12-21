#!/usr/bin/env python3
"""Avvia Skycrome da Pythonista, da Juno o dal terminale."""
import importlib
from pathlib import Path
import sys


def _detach_packages():
    # Pythonista can keep a complete previous release in sys.modules even
    # after the user extracts a new build in the very same directory.
    return {key: sys.modules.pop(key) for key in tuple(sys.modules)
            if key.partition('.')[0] in ('cielo', 'skymobile')}


def run(argv=None):
    here = Path(__file__).resolve().parent
    original = sys.path[:]
    previous = _detach_packages()
    try:
        sys.path[:0] = [str(here), str(here.parent)]
        importlib.invalidate_caches()
        from skymobile import host
        host.run(argv)
    finally:
        _detach_packages()
        sys.modules.update(previous)
        sys.path[:] = original


if __name__ == '__main__':
    run()
