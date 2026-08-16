"""Qt table model presenting Article records."""
from __future__ import annotations

from typing import Any, Iterable

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, pyqtSignal

from medref.domain.article import Article


class ArticleTableModel(QAbstractTableModel):
    COLUMNS = ["★", "Title", "Authors", "Journal", "Year", "Cited by", "Sources", "PDF"]
    STAR, TITLE, AUTHORS, JOURNAL, YEAR, CITED, SOURCES, STATE = range(8)

    #: Emitted when the user toggles a star, so it can be persisted.
    starred_changed = pyqtSignal(object)   # Article

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._articles: list[Article] = []
        self._index_by_key: dict[str, int] = {}

    # ---------- Qt plumbing ----------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._articles)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        article = self._articles[index.row()]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            return {
                self.STAR: "★" if article.starred else "☆",
                self.TITLE: article.title,
                self.AUTHORS: article.authors_display,
                self.JOURNAL: article.journal,
                self.YEAR: article.year,
                self.CITED: article.cited_by,
                self.SOURCES: ", ".join(sorted(article.sources)),
                self.STATE: article.state.label,
            }[col]

        if role == Qt.ItemDataRole.ToolTipRole:
            if col == self.STAR:
                return ("In your library — click to remove" if article.starred
                        else "Click to add to My library")
            return article.title if col == self.TITLE else None

        if role == Qt.ItemDataRole.TextAlignmentRole and col == self.STAR:
            return int(Qt.AlignmentFlag.AlignCenter)

        # Sort numerically rather than lexically on the numeric columns.
        if role == Qt.ItemDataRole.UserRole:
            if col == self.YEAR:
                return article.year or 0
            if col == self.CITED:
                return article.cited_by or 0
            if col == self.STAR:
                return 1 if article.starred else 0
            return self.data(index, Qt.ItemDataRole.DisplayRole)

        return None

    # ---------- content management ----------

    def toggle_star(self, row: int) -> Article | None:
        """Flip the star on a row and report the article so it can be saved."""
        article = self.article_at(row)
        if article is None:
            return None
        article.starred = not article.starred
        self._emit_row_changed(row)
        self.starred_changed.emit(article)
        return article

    def remove(self, article: Article) -> None:
        row = self._index_by_key.get(article.key)
        if row is None:
            return
        self.beginRemoveRows(QModelIndex(), row, row)
        self._articles.pop(row)
        self.endRemoveRows()
        # Rebuild the index: every row after the removed one has shifted up.
        self._index_by_key = {a.key: i for i, a in enumerate(self._articles)}

    def article_at(self, row: int) -> Article | None:
        if 0 <= row < len(self._articles):
            return self._articles[row]
        return None

    @property
    def articles(self) -> list[Article]:
        return self._articles

    def clear(self) -> None:
        self.beginResetModel()
        self._articles.clear()
        self._index_by_key.clear()
        self.endResetModel()

    def upsert_many(self, incoming: Iterable[Article]) -> int:
        """Merge a batch of results in. Returns the number of genuinely new articles."""
        fresh: list[Article] = []
        # Duplicates can appear within a single batch as well as against rows we
        # already hold, so pending new keys are tracked alongside the live index.
        pending: dict[str, Article] = {}
        for article in incoming:
            key = article.key
            existing_row = self._index_by_key.get(key)
            if existing_row is not None:
                self._articles[existing_row].merge(article)
                self._emit_row_changed(existing_row)
            elif key in pending:
                pending[key].merge(article)
            else:
                pending[key] = article
                fresh.append(article)

        if fresh:
            start = len(self._articles)
            self.beginInsertRows(QModelIndex(), start, start + len(fresh) - 1)
            for offset, article in enumerate(fresh):
                self._articles.append(article)
                self._index_by_key[article.key] = start + offset
            self.endInsertRows()
        return len(fresh)

    def row_of(self, article: Article) -> int | None:
        return self._index_by_key.get(article.key)

    def refresh(self, article: Article) -> None:
        row = self.row_of(article)
        if row is not None:
            self._emit_row_changed(row)

    def _emit_row_changed(self, row: int) -> None:
        self.dataChanged.emit(
            self.index(row, 0),
            self.index(row, len(self.COLUMNS) - 1),
        )
