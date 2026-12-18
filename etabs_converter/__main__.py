# -*- coding: utf-8 -*-
"""Allow ``python -m etabs_converter`` as well as the console script."""
import sys

from .main import main

if __name__ == "__main__":
    sys.exit(main())
