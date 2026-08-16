"""The library page — a screen of its own, not a tab inside the search view.

Deliberately laid out differently from the search workspace: no strategy panel
(there is nothing to search here), a header that names the collection and acts
on all of it, and the table given the room the panel used to take.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from medref.ui.theme import BORDER, PRIMARY_DARK, SURFACE, TEXT_MUTED
from medref.ui.workspace.detail_pane import DetailPane
from medref.ui.workspace.results_view import ResultsView
from medref.ui.workspace.table_model import ArticleTableModel


class LibraryPage(QWidget):
    back_requested = pyqtSignal()
    download_all_requested = pyqtSignal()
    export_requested = pyqtSignal()
    download_requested = pyqtSignal(object)   # Article, from the detail pane
    settings_requested = pyqtSignal()

    def __init__(self, model: ArticleTableModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = model
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ---- header bar: identity on the left, actions on the right ----
        header = QWidget()
        header.setStyleSheet(
            f"background: {SURFACE}; border-bottom: 1px solid {BORDER};"
        )
        bar = QHBoxLayout(header)
        bar.setContentsMargins(18, 12, 18, 12)
        bar.setSpacing(10)

        self.back_btn = QPushButton("←  Back to search")
        self.back_btn.clicked.connect(self.back_requested.emit)
        bar.addWidget(self.back_btn)

        title = QLabel("★  My library")
        title.setStyleSheet(
            f"font-size: 16px; font-weight: 700; color: {PRIMARY_DARK};"
            "background: transparent; padding-left: 6px;"
        )
        bar.addWidget(title)

        self.count_label = QLabel()
        self.count_label.setStyleSheet(
            f"color: {TEXT_MUTED}; background: transparent;"
        )
        bar.addWidget(self.count_label)
        bar.addStretch(1)

        self.download_btn = QPushButton("Download all PDFs")
        self.download_btn.setToolTip("Fetch every free PDF for the articles you have starred.")
        self.download_btn.clicked.connect(self.download_all_requested.emit)
        bar.addWidget(self.download_btn)

        self.export_btn = QPushButton("Export (RIS)…")
        self.export_btn.setToolTip("Send this collection to Zotero, EndNote or Mendeley.")
        self.export_btn.clicked.connect(self.export_requested.emit)
        bar.addWidget(self.export_btn)

        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setFixedWidth(38)
        self.settings_btn.setToolTip("Settings")
        self.settings_btn.clicked.connect(self.settings_requested.emit)
        bar.addWidget(self.settings_btn)
        layout.addWidget(header)

        # ---- empty-state hint, shown only while nothing is starred ----
        self.empty_label = QLabel(
            "Nothing starred yet.\n\n"
            "In the search results, click the ★ in the first column of any\n"
            "article to keep it here."
        )
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 14px; background: transparent;"
        )
        layout.addWidget(self.empty_label)

        # ---- two panes: the collection, and the selected article ----
        self.results = ResultsView(self._model)
        self.results.load_more_btn.setVisible(False)     # nothing to page here
        self.results.filter_edit.setPlaceholderText("Filter your library…")
        self.detail = DetailPane()
        self.detail.settings_btn.setVisible(False)       # the header has one
        self.detail.download_requested.connect(self.download_requested.emit)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.results)
        self.splitter.addWidget(self.detail)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([900, 400])
        layout.addWidget(self.splitter, 1)

        self.results.selection_changed.connect(self.detail.set_article)

    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Update the count and swap between the table and the empty hint."""
        count = self._model.rowCount()
        self.count_label.setText(
            f"{count} article{'s' if count != 1 else ''}" if count else ""
        )
        self.empty_label.setVisible(count == 0)
        self.splitter.setVisible(count > 0)
        for button in (self.download_btn, self.export_btn):
            button.setEnabled(count > 0)
