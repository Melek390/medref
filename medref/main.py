"""Entry point: `python run.py` or `python -m medref`."""
from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from medref.core.config import APP_NAME
from medref.core.logging import configure_logging
from medref.ui import MainWindow
from medref.ui.theme import QSS, apply_palette


def main() -> int:
    configure_logging()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")      # consistent base for the stylesheet across platforms
    apply_palette(app)
    app.setStyleSheet(QSS)

    window = MainWindow()
    window.show()
    window.welcome.start()      # play the greeting once the window is visible
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
