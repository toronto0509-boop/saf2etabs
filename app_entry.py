# -*- coding: utf-8 -*-
"""PyInstaller entry point.

Kept at the project root so the frozen app imports `etabs_converter` as a
normal package; the GUI module itself uses relative imports and cannot be
used directly as the top-level frozen script.
"""
from etabs_converter.gui import main

if __name__ == "__main__":
    raise SystemExit(main())
