"""Right-hand pane: full record, plus the assisted-access actions for the
articles we cannot download legally."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QGuiApplication
from PyQt6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from medref.core.config import settings
from medref.domain.article import Article, DownloadState


def open_in_explorer(path: Path) -> None:
    """Reveal a file in the OS file manager."""
    if sys.platform.startswith("win"):
        subprocess.run(["explorer", "/select,", str(path)], check=False)
    elif sys.platform == "darwin":
        subprocess.run(["open", "-R", str(path)], check=False)
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))


class DetailPane(QWidget):
    download_requested = pyqtSignal(object)   # Article
    settings_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._article: Article | None = None
        self._build()
        self.set_article(None)

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        header = QHBoxLayout()
        self.title_label = QLabel()
        self.title_label.setWordWrap(True)
        self.title_label.setStyleSheet("font-size: 14px; font-weight: 600;")
        header.addWidget(self.title_label, 1)

        self.settings_btn = QPushButton("⚙  Settings")
        self.settings_btn.setToolTip("Download folder, institutional access, API keys…")
        self.settings_btn.clicked.connect(self.settings_requested.emit)
        header.addWidget(self.settings_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.meta_label = QLabel()
        self.meta_label.setWordWrap(True)
        self.meta_label.setStyleSheet("color: palette(mid);")
        layout.addWidget(self.meta_label)

        self.abstract = QTextBrowser()
        self.abstract.setOpenExternalLinks(True)
        layout.addWidget(self.abstract, 1)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        actions = QGroupBox("Access")
        grid = QGridLayout(actions)
        self.download_btn = self._button("Download PDF", self._download, grid, 0, 0)
        self.open_pdf_btn = self._button("Open PDF", self._open_pdf, grid, 0, 1)
        self.publisher_btn = self._button("Publisher page", self._open_publisher, grid, 1, 0)
        self.proxy_btn = self._button("Open via institution", self._open_proxy, grid, 1, 1)
        self.email_btn = self._button("Email the author", self._email_author, grid, 2, 0)
        self.copy_btn = self._button("Copy citation", self._copy_citation, grid, 2, 1)
        layout.addWidget(actions)

    def _button(self, text, slot, grid, row, col) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(slot)
        grid.addWidget(button, row, col)
        return button

    # ------------------------------------------------------------------

    @property
    def current_article(self) -> Article | None:
        return self._article

    def set_article(self, article: Article | None) -> None:
        self._article = article
        if article is None:
            self.title_label.setText("No article selected")
            self.meta_label.clear()
            self.abstract.clear()
            self.status_label.clear()
            for button in (
                self.download_btn, self.open_pdf_btn, self.publisher_btn,
                self.proxy_btn, self.email_btn, self.copy_btn,
            ):
                button.setEnabled(False)
            return

        self.title_label.setText(article.title or "(untitled)")
        bits = [b for b in (", ".join(article.authors), article.journal, str(article.year or "")) if b]
        ids = [f"DOI {article.doi}" if article.doi else "", f"PMID {article.pmid}" if article.pmid else ""]
        self.meta_label.setText(" · ".join(bits) + ("\n" + " · ".join(i for i in ids if i) if any(ids) else ""))
        self.abstract.setPlainText(article.abstract or "No abstract available.")

        downloaded = article.state is DownloadState.DONE and article.pdf_path
        unavailable = article.state in (DownloadState.FAILED, DownloadState.PAYWALLED)
        self.status_label.setText(self._status_text(article))
        self.status_label.setStyleSheet(
            f"color: {'#6D817E' if not unavailable else '#B4661B'};"
        )
        # Nothing to download once it is here, and nothing to retry once every
        # open-access candidate has been tried and rejected.
        self.download_btn.setEnabled(
            bool(article.pdf_candidates) and not downloaded and not unavailable
        )
        self.open_pdf_btn.setEnabled(bool(downloaded))
        self.publisher_btn.setEnabled(bool(article.publisher_url))
        self.proxy_btn.setEnabled(bool(article.publisher_url))
        self.email_btn.setEnabled(True)
        self.copy_btn.setEnabled(True)

    def _status_text(self, article: Article) -> str:
        """Plain language only. The URLs and HTTP codes live in the log file."""
        if article.state is DownloadState.DONE:
            return f"✔ Saved to {article.pdf_path}"
        if article.state is DownloadState.PAYWALLED:
            return (
                "No free copy of this paper was found.\n"
                "Open it through your institution below, or ask the author — "
                "authors are allowed to share their own work on request."
            )
        if article.state is DownloadState.FAILED:
            reason = article.error or "No free copy of this paper could be downloaded."
            return f"{reason}\nYou can still open it through your institution below."
        if article.state is DownloadState.DOWNLOADING:
            return "Downloading…"
        if article.pdf_candidates:
            count = len(article.pdf_candidates)
            return f"A free copy looks available ({count} source{'s' if count > 1 else ''})."
        return ""

    # ---------- actions ----------

    def _download(self) -> None:
        if self._article is not None:
            self.download_requested.emit(self._article)

    def _open_pdf(self) -> None:
        if self._article and self._article.pdf_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._article.pdf_path))

    def _open_publisher(self) -> None:
        if self._article and self._article.publisher_url:
            QDesktopServices.openUrl(QUrl(self._article.publisher_url))

    def _open_proxy(self) -> None:
        if not self._article or not self._article.publisher_url:
            return
        if not settings.proxy_prefix:
            prefix, ok = QInputDialog.getText(
                self,
                "Institutional proxy",
                "Paste your library's proxy prefix, e.g.\n"
                "https://login.ezproxy.your-university.edu/login?url=",
            )
            if not ok or not prefix.strip():
                return
            settings.proxy_prefix = prefix.strip()
            settings.save_user_settings()   # remembered for good, not just this session
        QDesktopServices.openUrl(QUrl(settings.proxy_prefix + self._article.publisher_url))

    def _email_author(self) -> None:
        article = self._article
        if article is None:
            return
        subject = f"Request for a copy of your paper: {article.title[:120]}"
        body = (
            f"Dear Dr. {article.first_author.split()[0] if article.first_author else '[author]'},\n\n"
            f"I am a physician conducting research and I came across your paper:\n\n"
            f"  {article.title}\n"
            f"  {article.journal} {article.year or ''}"
            f"{chr(10) + '  https://doi.org/' + article.doi if article.doi else ''}\n\n"
            "Unfortunately I do not have institutional access to the full text. "
            "Would you be willing to share a copy for my research?\n\n"
            "Thank you very much for your time.\n\nKind regards,\n"
        )
        QDesktopServices.openUrl(QUrl(f"mailto:?subject={quote(subject)}&body={quote(body)}"))

    def _copy_citation(self) -> None:
        article = self._article
        if article is None:
            return
        citation = (
            f"{', '.join(article.authors[:6])}{' et al.' if len(article.authors) > 6 else ''}. "
            f"{article.title}. {article.journal}. {article.year or 'n.d.'}."
            f"{' doi:' + article.doi if article.doi else ''}"
        )
        QGuiApplication.clipboard().setText(citation)
        self.status_label.setText("Citation copied to clipboard.")
