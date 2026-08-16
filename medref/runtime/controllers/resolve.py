"""Works out which articles have a legally free PDF."""
from __future__ import annotations

from PyQt6.QtCore import QObject, QThreadPool, pyqtSignal

from medref.access.resolver import OAResolver
from medref.domain.article import Article, DownloadState
from medref.runtime.tasks import Task

class ResolveController(QObject):
    """Works out which articles have a legally free PDF."""

    resolved = pyqtSignal(object)   # Article
    busy = pyqtSignal(bool)

    def __init__(self, pool: QThreadPool, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = pool
        self._resolver = OAResolver()
        self._pending = 0

    def resolve(self, articles: list[Article]) -> None:
        targets = [a for a in articles if a.state is DownloadState.UNKNOWN]
        if not targets:
            return
        self._pending += len(targets)
        self.busy.emit(True)
        for article in targets:
            task = Task(self._resolver.resolve, article)
            task.signals.done.connect(self._on_done)
            task.signals.failed.connect(lambda _msg: self._on_done(None))
            self._pool.start(task)

    def _on_done(self, article: object) -> None:
        if isinstance(article, Article):
            self.resolved.emit(article)
        self._pending -= 1
        if self._pending <= 0:
            self._pending = 0
            self.busy.emit(False)
