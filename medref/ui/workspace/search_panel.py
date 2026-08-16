"""Left-hand panel: topic in, editable search strategy out, then search."""
from __future__ import annotations

from datetime import date

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from medref.core.config import settings
from medref.search import KeywordPlan
from medref.search.sources import ALL_SOURCES, YearRange


class SearchPanel(QWidget):
    home_requested = pyqtSignal()
    generate_requested = pyqtSignal(str)
    terms_edited = pyqtSignal()                      # rebuild the queries locally
    search_requested = pyqtSignal(object, list, object)  # KeywordPlan, sources, YearRange|None
    stop_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # --- back to the welcome screen, mirroring the library page's header ---
        top = QHBoxLayout()
        self.home_btn = QPushButton("←  Back to home")
        self.home_btn.setToolTip("Return to the welcome screen")
        self.home_btn.clicked.connect(self.home_requested.emit)
        top.addWidget(self.home_btn)
        top.addStretch(1)
        layout.addLayout(top)
        layout.addSpacing(6)

        # --- topic ---
        layout.addWidget(QLabel("<b>Thesis title / research topic</b>"))
        self.topic_edit = QPlainTextEdit()
        self.topic_edit.setPlaceholderText(
            "e.g. Effect of early mobilisation on ICU-acquired weakness in mechanically "
            "ventilated adults"
        )
        self.topic_edit.setMinimumHeight(80)
        self.topic_edit.setMaximumHeight(110)
        layout.addWidget(self.topic_edit)

        self.generate_btn = QPushButton("Generate search strategy")
        self.generate_btn.clicked.connect(
            lambda: self.generate_requested.emit(self.topic_edit.toPlainText().strip())
        )
        layout.addWidget(self.generate_btn)

        # --- strategy (editable) ---
        strategy = QGroupBox("Search strategy — edit any field")
        form = QFormLayout(strategy)
        form.setVerticalSpacing(9)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        # Separated by ';' rather than ',' — MeSH descriptors are inverted and
        # contain commas themselves ("Respiration, Artificial").
        self.mesh_edit = QLineEdit()
        self.mesh_edit.setPlaceholderText("MeSH descriptors, separated by ;")
        self.mesh_edit.setToolTip(
            "Official MeSH descriptors, separated by semicolons.\n"
            "Semicolons, not commas — MeSH descriptors contain commas themselves,\n"
            "e.g.  Respiration, Artificial ; Muscle Weakness ; Critical Illness\n"
            "Edit these, then press 'Rebuild query from terms' to apply them."
        )
        self.keywords_edit = QLineEdit()
        self.keywords_edit.setPlaceholderText("free-text terms, separated by ;")
        self.keywords_edit.setToolTip(
            "Free-text terms and synonyms, separated by semicolons.\n"
            "Searched in title and abstract.\n"
            "Edit these, then press 'Rebuild query from terms' to apply them."
        )
        self.pubmed_edit = QPlainTextEdit()
        # Minimums, not just maximums: otherwise a short window squeezes these
        # multi-line editors down to a single unusable line.
        self.pubmed_edit.setMinimumHeight(84)
        self.pubmed_edit.setMaximumHeight(130)
        self.pubmed_edit.setPlaceholderText("Boolean PubMed query")
        self.europepmc_edit = QLineEdit()
        self.europepmc_edit.setPlaceholderText("Quoted-phrase boolean query")
        self.europepmc_edit.setToolTip(
            "Europe PMC boolean syntax: synonyms joined with OR inside brackets,\n"
            "concepts joined with AND. Semantic Scholar has no query language,\n"
            "so it receives the plain terms instead."
        )

        form.addRow("MeSH:", self.mesh_edit)
        form.addRow("Keywords:", self.keywords_edit)
        form.addRow("PubMed query:", self.pubmed_edit)
        form.addRow("Europe PMC query:", self.europepmc_edit)

        # Editing a term list rebuilds both queries immediately, in code —
        # no button, no second model call.
        self.mesh_edit.editingFinished.connect(self.terms_edited.emit)
        self.keywords_edit.editingFinished.connect(self.terms_edited.emit)
        layout.addWidget(strategy)

        self.notes_label = QLabel("")
        self.notes_label.setWordWrap(True)
        self.notes_label.setStyleSheet("color: palette(mid);")
        layout.addWidget(self.notes_label)

        # --- sources ---
        sources_box = QGroupBox("Sources")
        sources_layout = QVBoxLayout(sources_box)
        self.source_checks: dict[str, QCheckBox] = {}
        for source_cls in ALL_SOURCES:
            check = QCheckBox(source_cls.name)
            check.setChecked(source_cls.default_enabled)
            if source_cls.hint:
                check.setToolTip(source_cls.hint)
            self.source_checks[source_cls.name] = check
            sources_layout.addWidget(check)
        layout.addWidget(sources_box)

        # --- publication-year filter ---
        current_year = date.today().year
        years_box = QGroupBox("Publication year")
        years_layout = QVBoxLayout(years_box)
        self.year_enabled = QCheckBox("Limit by publication year")
        self.year_enabled.setChecked(False)
        years_layout.addWidget(self.year_enabled)

        row = QHBoxLayout()
        self.year_from = QSpinBox()
        self.year_from.setRange(1800, current_year + 1)
        self.year_from.setValue(current_year - 10)
        self.year_to = QSpinBox()
        self.year_to.setRange(1800, current_year + 1)
        self.year_to.setValue(current_year)
        self.year_to.setSpecialValueText("")   # placeholder for the open-ended hint
        row.addWidget(QLabel("From"))
        row.addWidget(self.year_from)
        row.addWidget(QLabel("to"))
        row.addWidget(self.year_to)
        row.addStretch(1)
        years_layout.addLayout(row)

        shortcuts = QHBoxLayout()
        for label, span in (("Last 5 y", 5), ("Last 10 y", 10), ("Last 20 y", 20)):
            button = QPushButton(label)
            button.setToolTip(f"Limit to the last {span} years")
            button.clicked.connect(lambda _checked=False, s=span: self._apply_span(s))
            shortcuts.addWidget(button)
        years_layout.addLayout(shortcuts)
        layout.addWidget(years_box)

        self.year_enabled.toggled.connect(self._sync_year_controls)
        self.year_from.valueChanged.connect(self._clamp_years)
        self.year_to.valueChanged.connect(self._clamp_years)
        self._sync_year_controls(False)

        # --- options ---
        self.fetch_all = QCheckBox(
            f"Fetch all results automatically (up to {settings.max_auto_results})"
        )
        self.fetch_all.setChecked(True)
        self.fetch_all.setToolTip(
            "Keep paging every source until they run out, instead of making you\n"
            "press 'Load more results'. Stops at the cap; press 'Load more results'\n"
            "to continue past it. Raise the cap with MAX_AUTO_RESULTS in .env."
        )
        layout.addWidget(self.fetch_all)

        self.exclude_non_articles = QCheckBox("Exclude conference abstracts & editorials")
        self.exclude_non_articles.setChecked(True)
        self.exclude_non_articles.setToolTip(
            "Databases index whole conference abstract books as single records\n"
            "(\"E-Posters\", \"UEG Week 2025 Poster Presentations\"). They match almost\n"
            "any query because one record holds hundreds of unrelated abstracts.\n"
            "This also drops editorials, errata and journal front matter."
        )
        layout.addWidget(self.exclude_non_articles)

        self.auto_download = QCheckBox("Automatically download free PDFs")
        self.auto_download.setChecked(True)
        layout.addWidget(self.auto_download)

        # --- run ---
        buttons = QHBoxLayout()
        self.search_btn = QPushButton("Search")
        self.search_btn.setDefault(True)
        self.search_btn.clicked.connect(self._emit_search)
        buttons.addWidget(self.search_btn, 1)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setVisible(False)
        self.stop_btn.clicked.connect(self.stop_requested.emit)
        buttons.addWidget(self.stop_btn)
        layout.addLayout(buttons)

        layout.addStretch(1)

        if not settings.has_llm:
            warning = QLabel(
                "No OpenRouter key found — strategy generation will fall back to using "
                "your topic as-is. Set OPEN_ROUTER_API_KEY in .env."
            )
            warning.setWordWrap(True)
            warning.setStyleSheet("color: #b36b00;")
            layout.addWidget(warning)

    # ------------------------------------------------------------------

    def set_plan(self, plan: KeywordPlan, terms_too: bool = True) -> None:
        """Show a plan. `terms_too=False` keeps the user's edited term lists
        intact and refreshes only the generated queries."""
        if terms_too:
            self.mesh_edit.setText("; ".join(plan.mesh_terms))
            self.keywords_edit.setText("; ".join(plan.keywords))
        self.pubmed_edit.setPlainText(plan.pubmed_query)
        self.europepmc_edit.setText(plan.europepmc_query)
        self.notes_label.setText(self.compose_note(plan))

    @staticmethod
    def compose_note(plan: KeywordPlan) -> str:
        """Only things the user must act on. The LLM's commentary and the
        per-term MeSH decisions go to the log file, not the panel."""
        return f"⚠ {plan.error}" if plan.error else ""

    @staticmethod
    def summarise(plan: KeywordPlan) -> str:
        """One line for the status bar."""
        bits = []
        if plan.concepts:
            bits.append(f"{len(plan.concepts)} concepts")
        if plan.mesh_terms:
            bits.append(f"{len(plan.mesh_terms)} MeSH terms")
        if plan.mesh_changes:
            bits.append(f"{plan.mesh_changes} adjusted — see log")
        return "Strategy ready" + (" · " + " · ".join(bits) if bits else "")

    @staticmethod
    def _split(text: str) -> list[str]:
        """Split on ';'. Commas are *not* separators: MeSH descriptors are
        inverted and contain them ("Respiration, Artificial")."""
        return [t.strip() for t in text.split(";") if t.strip()]

    def current_plan(self) -> KeywordPlan:
        """Whatever is in the boxes right now — the user may have edited it."""
        return KeywordPlan(
            mesh_terms=self._split(self.mesh_edit.text()),
            keywords=self._split(self.keywords_edit.text()),
            pubmed_query=self.pubmed_edit.toPlainText().strip(),
            europepmc_query=self.europepmc_edit.text().strip(),
        )

    def topic(self) -> str:
        return self.topic_edit.toPlainText().strip()

    def enabled_sources(self) -> list[str]:
        return [name for name, check in self.source_checks.items() if check.isChecked()]

    # ---------- year filter ----------

    def year_range(self) -> YearRange | None:
        if not self.year_enabled.isChecked():
            return None
        return YearRange(start=self.year_from.value(), end=self.year_to.value())

    def _sync_year_controls(self, enabled: bool) -> None:
        for widget in (self.year_from, self.year_to):
            widget.setEnabled(enabled)

    def _clamp_years(self) -> None:
        """Keep 'from' <= 'to' without fighting the user mid-edit."""
        if self.year_from.value() > self.year_to.value():
            sender = self.sender()
            if sender is self.year_from:
                self.year_to.setValue(self.year_from.value())
            else:
                self.year_from.setValue(self.year_to.value())

    def _apply_span(self, span_years: int) -> None:
        current_year = date.today().year
        self.year_enabled.setChecked(True)
        self.year_to.setValue(current_year)
        self.year_from.setValue(current_year - span_years + 1)

    def set_generating(self, busy: bool) -> None:
        self.generate_btn.setEnabled(not busy)
        self.generate_btn.setText("Generating…" if busy else "Generate search strategy")

    def set_searching(self, busy: bool) -> None:
        self.search_btn.setEnabled(not busy)
        self.search_btn.setText("Searching…" if busy else "Search")
        self.stop_btn.setVisible(busy)
        self.stop_btn.setEnabled(busy)

    def _emit_search(self) -> None:
        plan = self.current_plan()
        if not plan.pubmed_query and not plan.europepmc_query:
            # Nothing generated yet: fall back to the raw topic.
            topic = self.topic_edit.toPlainText().strip()
            if not topic:
                return
            plan.pubmed_query = plan.europepmc_query = topic
            self.europepmc_edit.setText(topic)
        self.search_requested.emit(plan, self.enabled_sources(), self.year_range())
