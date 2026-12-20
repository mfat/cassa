#!/usr/bin/env python3
"""Run Cassa from a source checkout: ``./run.py`` or ``python3 run.py``."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cassa.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
