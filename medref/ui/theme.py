"""Light theme: white surfaces, mint-green accents, soft rounded cards."""
from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette

# ---- palette ----
BG = "#F2F8F6"          # page background, very pale mint
SURFACE = "#FFFFFF"     # cards, inputs, table
PRIMARY = "#2FA98C"     # mint green
PRIMARY_DARK = "#248B75"
PRIMARY_SOFT = "#E4F3EE"  # tinted fills, hovers, selection
TEXT = "#1D2B29"
TEXT_MUTED = "#6D817E"
BORDER = "#DCE9E5"
WARNING = "#B4661B"
DANGER = "#C0453B"


def apply_palette(app) -> None:
    """Set a light QPalette so palette(...) references in widget styles resolve."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(SURFACE))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#F7FBFA"))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(SURFACE))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(PRIMARY))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(SURFACE))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Mid, QColor(TEXT_MUTED))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(TEXT_MUTED))
    app.setPalette(palette)


QSS = f"""
QWidget {{
    background: {BG};
    color: {TEXT};
    font-size: 13px;
}}

QMainWindow, QDialog {{ background: {BG}; }}

/* ---- grouping ---- */
QGroupBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 12px;
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: {TEXT_MUTED};
    font-weight: 600;
}}

/* ---- inputs ---- */
QLineEdit, QPlainTextEdit, QTextBrowser, QSpinBox, QComboBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 7px 10px;
    selection-background-color: {PRIMARY};
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {PRIMARY};
}}
QLineEdit:disabled, QSpinBox:disabled, QPlainTextEdit:disabled {{
    background: #F4F7F6;
    color: {TEXT_MUTED};
}}

/* ---- buttons ---- */
QPushButton {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 8px 14px;
    font-weight: 600;
    color: {TEXT};
}}
QPushButton:hover  {{ background: {PRIMARY_SOFT}; border-color: {PRIMARY}; }}
QPushButton:pressed{{ background: #D6EDE6; }}
QPushButton:disabled {{ color: #A8B8B5; background: #F4F7F6; border-color: {BORDER}; }}
QPushButton:default {{
    background: {PRIMARY};
    border: 1px solid {PRIMARY};
    color: #FFFFFF;
}}
QPushButton:default:hover   {{ background: {PRIMARY_DARK}; border-color: {PRIMARY_DARK}; }}
QPushButton:default:disabled{{ background: #A9D8CB; border-color: #A9D8CB; color: #FFFFFF; }}

/* ---- table ---- */
QTableView {{
    background: {SURFACE};
    alternate-background-color: #F7FBFA;
    border: 1px solid {BORDER};
    border-radius: 12px;
    gridline-color: #EDF4F2;
    selection-background-color: {PRIMARY_SOFT};
    selection-color: {TEXT};
    outline: 0;
}}
QTableView::item {{ padding: 7px 6px; border: 0; }}
QTableView::item:selected {{ background: {PRIMARY_SOFT}; color: {TEXT}; }}
QHeaderView::section {{
    background: #EDF5F3;
    color: {TEXT_MUTED};
    padding: 8px 6px;
    border: 0;
    border-right: 1px solid {BORDER};
    border-bottom: 1px solid {BORDER};
    font-weight: 600;
}}
QHeaderView::section:first {{ border-top-left-radius: 12px; }}
QHeaderView::section:last  {{ border-top-right-radius: 12px; border-right: 0; }}
QHeaderView::section:hover {{ background: {PRIMARY_SOFT}; }}
/* Keep the sort arrow inside its own section instead of letting it claim a
   sliver of its own between two headings. */
QHeaderView::up-arrow, QHeaderView::down-arrow {{
    subcontrol-origin: content;
    subcontrol-position: center right;
    width: 9px; height: 9px; right: 4px;
}}
/* A resize handle is easier to grab with a little breathing room. */
QHeaderView {{ background: #EDF5F3; border: 0; }}

/* ---- checkboxes ---- */
QCheckBox {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{
    width: 17px; height: 17px;
    border: 1px solid #C3D6D1;
    border-radius: 5px;
    background: {SURFACE};
}}
QCheckBox::indicator:hover  {{ border-color: {PRIMARY}; }}
QCheckBox::indicator:checked{{ background: {PRIMARY}; border-color: {PRIMARY}; }}

/* ---- chrome ---- */
QMenuBar {{ background: {SURFACE}; border-bottom: 1px solid {BORDER}; }}
QMenuBar::item {{ padding: 7px 12px; background: transparent; }}
QMenuBar::item:selected {{ background: {PRIMARY_SOFT}; border-radius: 6px; }}
/* The page you are already on: green and inert. Only the current nav entry is
   ever disabled, so styling ":disabled" green rather than grey is unambiguous. */
QMenuBar::item:disabled {{
    color: {PRIMARY_DARK};
    background: {PRIMARY_SOFT};
    border-radius: 6px;
    font-weight: 700;
}}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px; border-radius: 6px; }}
QMenu::item:selected {{ background: {PRIMARY_SOFT}; }}

QStatusBar {{ background: {SURFACE}; border-top: 1px solid {BORDER}; color: {TEXT_MUTED}; }}
QStatusBar::item {{ border: 0; }}

QProgressBar {{
    background: {PRIMARY_SOFT};
    border: 0; border-radius: 7px;
    height: 14px; text-align: center;
    color: {TEXT}; font-size: 11px;
}}
QProgressBar::chunk {{ background: {PRIMARY}; border-radius: 7px; }}

QSplitter::handle {{ background: transparent; width: 8px; }}

QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 10px; background: {SURFACE}; top: -1px; }}
QTabBar::tab {{
    background: transparent; color: {TEXT_MUTED};
    padding: 8px 16px; margin-right: 4px;
    border: 1px solid transparent; border-radius: 8px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {SURFACE}; color: {PRIMARY_DARK}; border-color: {BORDER}; }}

QScrollBar:vertical   {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: #C9DDD8; border-radius: 5px; min-height: 30px; min-width: 30px;
}}
QScrollBar::handle:hover {{ background: {PRIMARY}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QToolTip {{
    background: {SURFACE}; color: {TEXT};
    border: 1px solid {BORDER}; border-radius: 8px; padding: 6px;
}}
"""
