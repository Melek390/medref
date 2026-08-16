"""Results table with sorting and a text filter over the loaded set."""
from __future__ import annotations

from PyQt6.QtCore import QSortFilterProxyModel, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from medref.domain.article import Article
from medref.ui.workspace.table_model import ArticleTableModel


class ResultsView(QWidget):
    selection_changed = pyqtSignal(object)   # Article | None
    load_more_requested = pyqtSignal()

    def __init__(self, model: ArticleTableModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = model
        self._columns_sized = False

        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(model)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)   # filter across every column

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        top = QHBoxLayout()
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filter loaded results…")
        self.filter_edit.textChanged.connect(self.proxy.setFilterFixedString)
        top.addWidget(self.filter_edit, 1)
        self.count_label = QLabel("0 articles")
        top.addWidget(self.count_label)
        layout.addLayout(top)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        # Qt sorts by column 0 the moment sorting is enabled — which would rank
        # by the star and make an article jump to the top the instant you star
        # it. Start unsorted so rows stay in the order the sources returned them;
        # clicking a header still sorts.
        self.proxy.sort(-1)
        self.table.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        # Interactive everywhere so every column can be dragged wider or narrower.
        # Stretch/ResizeToContents would compute widths for you and ignore the drag.
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
        header.setSectionsMovable(True)        # columns can be reordered too
        header.setMinimumSectionSize(46)
        header.setHighlightSections(False)
        header.setSortIndicatorShown(True)
        # Double-clicking a divider still auto-fits that column to its contents.
        header.setCascadingSectionResizes(False)
        self.table.selectionModel().selectionChanged.connect(self._on_selection)
        self.table.clicked.connect(self._on_clicked)
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.fit_btn = QPushButton("Fit columns")
        self.fit_btn.setToolTip(
            "Reset the column widths to fit the window.\n"
            "Drag any divider to resize a column; double-click a divider to fit its contents."
        )
        self.fit_btn.clicked.connect(lambda: self.fit_columns(force=True))
        bottom.addWidget(self.fit_btn)
        bottom.addStretch(1)
        self.load_more_btn = QPushButton("Load more results")
        self.load_more_btn.clicked.connect(self.load_more_requested.emit)
        self.load_more_btn.setEnabled(False)
        bottom.addWidget(self.load_more_btn)
        layout.addLayout(bottom)

        model.rowsInserted.connect(self._update_count)
        model.modelReset.connect(self._update_count)

    # ------------------------------------------------------------------

    #: Share of the table width each column gets when widths are (re)fitted.
    PROPORTIONS = {
        ArticleTableModel.STAR: 0.035,
        ArticleTableModel.TITLE: 0.32,
        ArticleTableModel.AUTHORS: 0.145,
        ArticleTableModel.JOURNAL: 0.17,
        ArticleTableModel.YEAR: 0.055,
        ArticleTableModel.CITED: 0.065,
        ArticleTableModel.SOURCES: 0.11,
        ArticleTableModel.STATE: 0.10,
    }

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.fit_columns()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        # The first show happens before the splitter has given the table its real
        # width, so fitting there alone yields a 450px-wide guess. Keep trying on
        # resize until a sensible width exists — then never again, so the user's
        # own column widths are never overwritten.
        self.fit_columns()

    def fit_columns(self, force: bool = False) -> None:
        if self._columns_sized and not force:
            return
        width = self.table.viewport().width()
        if width < 400:      # layout has not settled yet
            return
        columns = list(self.PROPORTIONS.items())
        used = 0
        for column, share in columns[:-1]:
            size = max(38 if column == ArticleTableModel.STAR else 50, int(width * share))
            self.table.setColumnWidth(column, size)
            used += size
        # The last column takes whatever is left, so no empty strip is drawn
        # to the right of the table.
        last = columns[-1][0]
        self.table.setColumnWidth(last, max(60, width - used))
        self._columns_sized = True

    def selected_articles(self) -> list[Article]:
        rows = {index.row() for index in self.table.selectionModel().selectedRows()}
        articles = []
        for proxy_row in rows:
            source_row = self.proxy.mapToSource(self.proxy.index(proxy_row, 0)).row()
            article = self._model.article_at(source_row)
            if article is not None:
                articles.append(article)
        return articles

    def set_can_load_more(self, can: bool) -> None:
        self.load_more_btn.setEnabled(can)

    def _on_clicked(self, index) -> None:
        """A click in the star column toggles it; other columns just select."""
        if index.column() != ArticleTableModel.STAR:
            return
        source_row = self.proxy.mapToSource(index).row()
        self._model.toggle_star(source_row)

    def _on_selection(self) -> None:
        selected = self.selected_articles()
        self.selection_changed.emit(selected[0] if len(selected) == 1 else None)

    def _update_count(self) -> None:
        self.count_label.setText(f"{self._model.rowCount()} articles")
