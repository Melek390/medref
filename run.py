"""Launcher — start the app from here.

Exists so the IDE's Run button (and a plain `python run.py`) work: it puts the
project root on the import path before importing the `medref` package. Running
`medref/main.py` directly cannot work, because Python would put `medref/` on the
path instead of the project root and `import medref.core.config` would fail.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from medref.main import main  # noqa: E402 - must follow the sys.path setup above

if __name__ == "__main__":
    raise SystemExit(main())
