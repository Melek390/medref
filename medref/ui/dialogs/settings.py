"""Settings dialog.

Grouped by concern so new options have an obvious home. Values are written to
`data/settings.json`, which takes precedence over `.env`; leaving a field empty
falls back to whatever `.env` provides.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from medref.core.config import settings


class SettingsDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(620)
        self._build()
        self._load()

    # ------------------------------------------------------------------

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._general_tab(), "General")
        tabs.addTab(self._downloads_tab(), "Downloads")
        tabs.addTab(self._access_tab(), "Access")
        tabs.addTab(self._search_tab(), "Search")
        tabs.addTab(self._keys_tab(), "API keys")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _general_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Melek")
        self.name_edit.setToolTip("Used in the greeting on the welcome screen.")
        form.addRow("Your name:", self.name_edit)
        hint = QLabel("Shown on the welcome screen, e.g. “Good evening, Melek”.\n"
                      "Leave empty for an impersonal greeting.")
        hint.setStyleSheet("color: palette(mid);")
        form.addRow("", hint)
        return page

    def _downloads_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self.pdf_dir_edit = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._pick_folder)
        open_btn = QPushButton("Open")
        open_btn.setToolTip("Open this folder in Explorer")
        open_btn.clicked.connect(self._open_folder)
        row = QHBoxLayout()
        row.addWidget(self.pdf_dir_edit, 1)
        row.addWidget(browse)
        row.addWidget(open_btn)
        holder = QWidget()
        holder.setLayout(row)
        form.addRow("PDF folder:", holder)

        hint = QLabel(
            "Where downloaded PDFs are saved. Leave empty to use the default\n"
            f"({settings.data_dir / 'pdfs'}). Existing files are not moved."
        )
        hint.setStyleSheet("color: palette(mid);")
        form.addRow("", hint)

        note = QLabel(
            "PDFs download one at a time. Downloading several at once makes\n"
            "repositories answer with a throttle page instead of the file."
        )
        note.setStyleSheet("color: palette(mid);")
        form.addRow("", note)
        return page

    def _access_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self.email_edit = QLineEdit()
        self.email_edit.setPlaceholderText("you@university.edu")
        self.email_edit.setToolTip(
            "Not a credential. Free scholarly APIs ask callers to identify\n"
            "themselves; Unpaywall rejects placeholder addresses outright.\n"
            "Setting it enables the Unpaywall open-access resolver."
        )
        form.addRow("Contact email:", self.email_edit)

        self.proxy_edit = QLineEdit()
        self.proxy_edit.setPlaceholderText("https://login.ezproxy.your-university.edu/login?url=")
        self.proxy_edit.setToolTip(
            "Your library's proxy prefix. 'Open via institution' prepends it\n"
            "to the article's DOI link so paywalled papers open through your\n"
            "institutional subscription."
        )
        form.addRow("Institutional proxy:", self.proxy_edit)

        hint = QLabel(
            "These two settings are what turn 'paywalled' into 'one click away'\n"
            "for most subscription journals."
        )
        hint.setStyleSheet("color: palette(mid);")
        form.addRow("", hint)
        return page

    def _search_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self.max_results_spin = QSpinBox()
        self.max_results_spin.setRange(25, 10000)
        self.max_results_spin.setSingleStep(25)
        self.max_results_spin.setToolTip(
            "Ceiling for 'Fetch all results automatically'. Raising this makes\n"
            "broad searches slower and hits the databases harder."
        )
        form.addRow("Max records per search:", self.max_results_spin)

        self.page_size_spin = QSpinBox()
        self.page_size_spin.setRange(5, 100)
        self.page_size_spin.setSingleStep(5)
        self.page_size_spin.setToolTip("Records requested per source, per page.")
        form.addRow("Page size:", self.page_size_spin)
        return page

    def _keys_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self.openrouter_edit = QLineEdit()
        self.openrouter_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.openrouter_edit.setToolTip("Used to build MeSH search strategies.")
        form.addRow("OpenRouter key:", self.openrouter_edit)

        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("anthropic/claude-haiku-4.5")
        form.addRow("Model:", self.model_edit)

        self.ncbi_edit = QLineEdit()
        self.ncbi_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.ncbi_edit.setToolTip("Optional. Raises PubMed from 3 to 10 requests/second.")
        form.addRow("NCBI key:", self.ncbi_edit)

        self.core_edit = QLineEdit()
        self.core_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.core_edit.setToolTip(
            "Optional. Unlocks the CORE source and lets the open-access resolver\n"
            "look for author-deposited copies in university repositories.\n"
            "Free from core.ac.uk/services/api"
        )
        form.addRow("CORE key:", self.core_edit)

        self.s2_edit = QLineEdit()
        self.s2_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.s2_edit.setToolTip(
            "Optional but effectively required to use Semantic Scholar —\n"
            "the unauthenticated endpoint is heavily rate-limited."
        )
        form.addRow("Semantic Scholar key:", self.s2_edit)

        hint = QLabel(
            "Saved to data/settings.json (git-ignored). Leave a field empty to\n"
            "keep using the value from .env."
        )
        hint.setStyleSheet("color: palette(mid);")
        form.addRow("", hint)
        return page

    # ------------------------------------------------------------------

    def _load(self) -> None:
        self.name_edit.setText(settings.user_name)
        self.pdf_dir_edit.setText(settings.pdf_dir_override)
        self.pdf_dir_edit.setPlaceholderText(str(settings.data_dir / "pdfs"))
        self.email_edit.setText(settings.contact_email)
        self.proxy_edit.setText(settings.proxy_prefix)
        self.max_results_spin.setValue(settings.max_auto_results)
        self.page_size_spin.setValue(settings.page_size)
        self.openrouter_edit.setText(settings.openrouter_api_key)
        self.model_edit.setText(settings.llm_model)
        self.ncbi_edit.setText(settings.ncbi_api_key)
        self.core_edit.setText(settings.core_api_key)
        self.s2_edit.setText(settings.semantic_scholar_api_key)

    def _pick_folder(self) -> None:
        start = self.pdf_dir_edit.text().strip() or str(settings.pdf_dir)
        chosen = QFileDialog.getExistingDirectory(self, "Choose a folder for downloaded PDFs", start)
        if chosen:
            self.pdf_dir_edit.setText(chosen)

    def _open_folder(self) -> None:
        target = Path(self.pdf_dir_edit.text().strip() or settings.pdf_dir)
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _save(self) -> None:
        settings.user_name = self.name_edit.text().strip()
        settings.pdf_dir_override = self.pdf_dir_edit.text().strip()
        settings.contact_email = self.email_edit.text().strip()
        settings.proxy_prefix = self.proxy_edit.text().strip()
        settings.max_auto_results = self.max_results_spin.value()
        settings.page_size = self.page_size_spin.value()
        settings.openrouter_api_key = self.openrouter_edit.text().strip()
        settings.llm_model = self.model_edit.text().strip() or "anthropic/claude-haiku-4.5"
        settings.ncbi_api_key = self.ncbi_edit.text().strip()
        settings.core_api_key = self.core_edit.text().strip()
        settings.semantic_scholar_api_key = self.s2_edit.text().strip()

        settings.ensure_dirs()          # also repairs an unusable path
        settings.save_user_settings()
        self.accept()
