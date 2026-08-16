"""Main window: wires the panels to the controllers."""
from __future__ import annotations

import csv
from pathlib import Path

from PyQt6.QtCore import Qt, QThreadPool, QUrl
from PyQt6.QtGui import QAction, QDesktopServices
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QWidget,
)

from medref.core.config import APP_NAME, settings
from medref.runtime.controllers import (
    DownloadController,
    KeywordController,
    ResolveController,
    SearchController,
)
from medref.core.logging import log_file
from medref.domain.article import Article, DownloadState
from medref.ui.workspace.table_model import ArticleTableModel
from medref.search import KeywordPlan
from medref.search.keywords import rebuild_from_terms
from medref.search.sources import YearRange
from medref.storage.library import Library
from medref.ui.workspace.detail_pane import DetailPane
from medref.ui.workspace.results_view import ResultsView
from medref.ui.workspace.search_panel import SearchPanel
from medref.ui.dialogs.settings import SettingsDialog
from medref.ui.library import LibraryPage
from medref.ui.welcome.screen import WelcomeScreen


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — medical literature search")
        self.resize(1400, 860)

        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(max(8, self.pool.maxThreadCount()))
        self.library = Library()
        self.model = ArticleTableModel(self)          # search results
        self.library_model = ArticleTableModel(self)  # starred articles
        self._plan: KeywordPlan | None = None   # last generated strategy

        self.keywords = KeywordController(self.pool, self)
        self.search = SearchController(self.pool, self)
        self.resolver = ResolveController(self.pool, self)
        self.downloads = DownloadController(self.pool, self.library, self)

        self._build_ui()
        self._wire()
        self._refresh_library()

    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        self.search_panel = SearchPanel()
        self.results = ResultsView(self.model)
        self.detail = DetailPane()
        self.library_page = LibraryPage(self.library_model)

        # The panel is taller than a short window; without a scroll area Qt
        # compresses every row until the fields collapse into slivers.
        panel_scroll = QScrollArea()
        panel_scroll.setWidget(self.search_panel)
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setFrameShape(QFrame.Shape.NoFrame)
        panel_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel_scroll.setMinimumWidth(330)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(panel_scroll)
        splitter.addWidget(self.results)
        splitter.addWidget(self.detail)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([340, 700, 360])

        # Welcome screen first; the workspace slides in once a mode is chosen.
        self.welcome = WelcomeScreen()
        self.welcome.search_chosen.connect(self._enter_search)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.welcome)        # index 0 — welcome
        self.stack.addWidget(splitter)            # index 1 — search workspace
        self.stack.addWidget(self.library_page)   # index 2 — my library
        self.setCentralWidget(self.stack)

        self.status_label = QLabel("Ready")
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(220)
        self.progress.setVisible(False)
        self.statusBar().addWidget(self.status_label, 1)
        self.statusBar().addPermanentWidget(self.progress)

        # The menu bar is a navigation bar: "Main" and "My library" are plain
        # actions that switch page, not dropdowns. Everything else lives under
        # the compact "⋮" menu at the right, and the whole bar is hidden on the
        # welcome screen.
        self.main_action = QAction("&Main", self)
        self.main_action.setToolTip("Go to the search page")
        self.main_action.triggered.connect(self._show_results)
        self.menuBar().addAction(self.main_action)

        self.library_action = QAction("My &library", self)
        self.library_action.setToolTip("Go to your starred articles")
        self.library_action.triggered.connect(self._show_library)
        self.menuBar().addAction(self.library_action)

        more_menu = self.menuBar().addMenu("⋮")
        self._add_action(more_menu, "Download selected PDFs", self._download_selected)
        more_menu.addSeparator()
        self._add_action(more_menu, "Export results (CSV)…", lambda: self._export(all_articles=True))
        self._add_action(more_menu, "Export missing articles (CSV)…", lambda: self._export(all_articles=False))
        self._add_action(more_menu, "Export results (RIS)…", lambda: self._export_ris())
        more_menu.addSeparator()
        self._add_action(more_menu, "Open PDF folder", self._open_pdf_folder)
        self._add_action(more_menu, "Open log file", self._open_log)
        self._add_action(more_menu, "Settings…", self._open_settings)
        more_menu.addSeparator()
        self._add_action(more_menu, "Quit", self.close)

        self.stack.currentChanged.connect(self._sync_nav)
        self._sync_nav(self.stack.currentIndex())

    def _sync_nav(self, index: int) -> None:
        """Hide the bar on the welcome screen, and mark the page you are on.

        The current page's entry is disabled — it is styled green rather than
        greyed (see the QMenuBar::item:disabled rule) so it reads as "you are
        here" rather than "unavailable".
        """
        self.menuBar().setVisible(index != 0)
        self.main_action.setEnabled(index != 1)
        self.library_action.setEnabled(index != 2)
        self.main_action.setToolTip(
            "You are on the search page" if index == 1 else "Go to the search page"
        )
        self.library_action.setToolTip(
            "You are in your library" if index == 2 else "Go to your starred articles"
        )

    def _add_action(self, menu, text: str, slot) -> None:
        action = QAction(text, self)
        action.triggered.connect(slot)
        menu.addAction(action)

    def _wire(self) -> None:
        self.search_panel.home_requested.connect(self._go_home)
        self.search_panel.generate_requested.connect(self.keywords.generate)
        self.search_panel.terms_edited.connect(self._rebuild_queries)
        self.search_panel.search_requested.connect(self._start_search)
        self.keywords.busy.connect(self.search_panel.set_generating)
        self.keywords.ready.connect(self._on_plan)

        self.search.page_ready.connect(self._on_page)
        self.search.source_error.connect(self._on_source_error)
        self.search.stats_changed.connect(self._on_stats)
        self.search.busy.connect(self.search_panel.set_searching)
        self.search.busy.connect(lambda busy: self.results.set_can_load_more(not busy and self.search.has_more))
        self.search.exhausted_changed.connect(self._on_exhausted)
        self.search.fetch_progress.connect(self._on_fetch_progress)
        self.search.capped.connect(self._on_capped)
        self.search_panel.stop_requested.connect(self.search.stop)

        self.resolver.resolved.connect(self._on_resolved)

        self.downloads.updated.connect(self._on_download_update)
        self.downloads.progress.connect(self._on_download_progress)

        self.results.selection_changed.connect(self.detail.set_article)
        self.library_page.back_requested.connect(self._show_results)
        self.library_page.download_all_requested.connect(self._download_starred)
        self.library_page.export_requested.connect(self._export_library_ris)
        self.library_page.download_requested.connect(lambda a: self.downloads.enqueue([a]))
        self.library_page.settings_requested.connect(self._open_settings)
        self.model.starred_changed.connect(self._on_star_toggled)
        self.library_model.starred_changed.connect(self._on_star_toggled)
        self.results.load_more_requested.connect(self.search.load_more)
        self.detail.download_requested.connect(lambda a: self.downloads.enqueue([a]))
        self.detail.settings_requested.connect(self._open_settings)

    # ---------- search flow ----------

    def _on_plan(self, plan: object) -> None:
        assert isinstance(plan, KeywordPlan)
        self._plan = plan
        self.search_panel.set_plan(plan)
        self.status_label.setText(
            plan.error if plan.error else self.search_panel.summarise(plan)
        )

    def _rebuild_queries(self) -> None:
        """The user edited the MeSH or keyword list — regenerate both queries.

        Local and immediate: the concepts already exist, so this is string
        assembly rather than another model call.
        """
        panel = self.search_panel
        plan = rebuild_from_terms(
            self._plan or panel.current_plan(),
            panel._split(panel.mesh_edit.text()),
            panel._split(panel.keywords_edit.text()),
        )
        self._plan = plan
        panel.set_plan(plan, terms_too=False)
        self.status_label.setText("Queries rebuilt from your terms.")

    def _start_search(self, plan: object, sources: list, years: object = None) -> None:
        assert isinstance(plan, KeywordPlan)
        if not sources:
            QMessageBox.warning(self, "No sources", "Select at least one source to search.")
            return
        self.model.clear()
        self.detail.set_article(None)
        self.library.record_search(
            self.search_panel.topic(),
            {
                "pubmed_query": plan.pubmed_query,
                "europepmc_query": plan.europepmc_query,
                "years": years.describe() if isinstance(years, YearRange) else "all years",
            },
        )
        span = years.describe() if isinstance(years, YearRange) else "all years"
        self.status_label.setText(f"Searching… ({span})")
        self.search.start(
            plan,
            list(sources),
            years if isinstance(years, YearRange) else None,
            fetch_all=self.search_panel.fetch_all.isChecked(),
            exclude_non_articles=self.search_panel.exclude_non_articles.isChecked(),
        )

    def _on_fetch_progress(self, fetched: int, cap: int) -> None:
        self.status_label.setText(
            f"Fetching… {self.model.rowCount()} articles kept ({fetched} records scanned)"
        )

    def _on_capped(self, fetched: int) -> None:
        self.status_label.setText(
            f"Stopped at the {settings.max_auto_results}-record cap "
            f"({self.model.rowCount()} articles kept). "
            "Press 'Load more results' to continue."
        )

    def _on_exhausted(self, done: bool) -> None:
        self.results.set_can_load_more(not done)
        if done:
            kept = self.model.rowCount()
            downloaded = sum(1 for a in self.model.articles if a.state is DownloadState.DONE)
            self.status_label.setText(
                f"All sources exhausted · {kept} articles · {downloaded} PDFs downloaded"
            )

    def _on_page(self, source_name: str, articles: list) -> None:
        known = self.library.known_states()
        starred = self.library.starred_keys()
        for article in articles:
            state, pdf_path = known.get(article.key, (None, ""))
            if state == DownloadState.DONE.value and pdf_path and Path(pdf_path).exists():
                article.state = DownloadState.DONE
                article.pdf_path = pdf_path
            if article.key in starred:
                article.starred = True

        self.model.upsert_many(articles)
        self.library.upsert_many(articles)
        self.status_label.setText(f"{self.model.rowCount()} articles · resolving open access…")
        self.resolver.resolve(self.model.articles)

    def _on_source_error(self, message: str) -> None:
        self.status_label.setText(message)

    def _on_stats(self, totals: dict) -> None:
        parts = [f"{name}: {total:,}" for name, total in totals.items() if total is not None]
        if parts:
            self.statusBar().showMessage("Hits — " + " · ".join(parts), 8000)

    def _on_resolved(self, article: object) -> None:
        assert isinstance(article, Article)
        self.model.refresh(article)
        self.library.upsert(article)
        for pane in (self.detail, self.library_page.detail):
            if pane.current_article is article:
                pane.set_article(article)
        if self.search_panel.auto_download.isChecked() and article.state is DownloadState.AVAILABLE:
            self.downloads.enqueue([article])

    # ---------- downloads ----------

    def _download_selected(self) -> None:
        selected = self.results.selected_articles()
        if not selected:
            QMessageBox.information(self, "Nothing selected", "Select one or more rows first.")
            return
        self.downloads.enqueue(selected)

    def _on_download_update(self, article: object) -> None:
        assert isinstance(article, Article)
        self.model.refresh(article)
        for pane in (self.detail, self.library_page.detail):
            if pane.current_article is article:
                pane.set_article(article)

    def _on_download_progress(self, completed: int, total: int) -> None:
        if total == 0 or completed >= total:
            self.progress.setVisible(False)
            done = sum(1 for a in self.model.articles if a.state is DownloadState.DONE)
            self.status_label.setText(f"{self.model.rowCount()} articles · {done} PDFs downloaded")
            return
        self.progress.setVisible(True)
        self.progress.setMaximum(total)
        self.progress.setValue(completed)
        self.status_label.setText(f"Downloading PDFs… {completed}/{total}")

    # ---------- personal library ----------

    def _show_library(self) -> None:
        self._refresh_library()
        self.stack.setCurrentWidget(self.library_page)

    def _show_results(self) -> None:
        self.stack.setCurrentIndex(1)

    def _on_star_toggled(self, article: object) -> None:
        """Persist the star, then rebuild the library tab from the database.

        Reloading rather than patching keeps the two tabs consistent even when
        the same paper is held as separate objects in each model.
        """
        assert isinstance(article, Article)
        self.library.upsert(article)
        self._refresh_library()
        self.status_label.setText(
            f"Added to My library: {article.title[:60]}" if article.starred
            else f"Removed from My library: {article.title[:60]}"
        )

    def _refresh_library(self) -> None:
        starred = self.library.starred()
        self.library_model.clear()
        self.library_model.upsert_many(starred)
        self.library_page.refresh()
        self.library_action.setText(
            f"My &library ({len(starred)})" if starred else "My &library"
        )

    def _download_starred(self) -> None:
        articles = list(self.library_model.articles)
        if not articles:
            QMessageBox.information(self, "Library empty",
                                    "Star some articles first — click the ★ column.")
            return
        self.downloads.enqueue(articles)

    def _export_library_ris(self) -> None:
        if not self.library_model.articles:
            QMessageBox.information(self, "Library empty", "Nothing starred yet.")
            return
        self._export_ris(list(self.library_model.articles), "my-library.ris")

    def _open_pdf_folder(self) -> None:
        settings.pdf_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(settings.pdf_dir)))

    def _enter_search(self) -> None:
        self.stack.setCurrentIndex(1)
        self.status_label.setText("Enter a thesis title or topic to begin.")
        self.search_panel.topic_edit.setFocus()

    def _go_home(self) -> None:
        self.stack.setCurrentIndex(0)
        self.welcome.start()

    def _open_log(self) -> None:
        path = log_file()
        if not path.exists():
            QMessageBox.information(self, "No log yet", "Nothing has been logged this session.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _open_settings(self) -> None:
        before = settings.pdf_dir
        if SettingsDialog(self).exec() and settings.pdf_dir != before:
            self.status_label.setText(f"PDFs will now be saved to {settings.pdf_dir}")

    # ---------- export ----------

    def _articles_for_export(self, all_articles: bool) -> list[Article]:
        if all_articles:
            return list(self.model.articles)
        return [a for a in self.model.articles if a.state is not DownloadState.DONE]

    def _export(self, all_articles: bool) -> None:
        articles = self._articles_for_export(all_articles)
        if not articles:
            QMessageBox.information(self, "Nothing to export", "No matching articles.")
            return
        default = "results.csv" if all_articles else "missing-articles.csv"
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", default, "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Title", "Authors", "Journal", "Year", "DOI", "PMID", "Status", "PDF path"])
            for a in articles:
                writer.writerow([
                    a.title, "; ".join(a.authors), a.journal, a.year or "",
                    a.doi, a.pmid, a.state.label, a.pdf_path,
                ])
        self.status_label.setText(f"Exported {len(articles)} articles to {path}")

    def _export_ris(self, articles: list | None = None, default: str = "results.ris") -> None:
        articles = list(articles) if articles else list(self.model.articles)
        if not articles:
            QMessageBox.information(self, "Nothing to export", "Run a search first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export RIS", default, "RIS (*.ris)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as handle:
            for a in articles:
                handle.write("TY  - JOUR\n")
                for author in a.authors:
                    handle.write(f"AU  - {author}\n")
                handle.write(f"TI  - {a.title}\n")
                if a.journal:
                    handle.write(f"JO  - {a.journal}\n")
                if a.year:
                    handle.write(f"PY  - {a.year}\n")
                if a.doi:
                    handle.write(f"DO  - {a.doi}\n")
                if a.abstract:
                    handle.write(f"AB  - {a.abstract}\n")
                handle.write("ER  - \n\n")
        self.status_label.setText(f"Exported {len(articles)} references to {path}")
