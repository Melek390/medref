"""Sequential PDF download queue."""
from __future__ import annotations

from PyQt6.QtCore import QObject, QThreadPool, pyqtSignal

from medref.access.downloader import PDFDownloader
from medref.domain.article import Article, DownloadState
from medref.runtime.tasks import Task
from medref.storage.library import Library

class DownloadController(QObject):
    """Downloads PDFs strictly one at a time.

    Concurrency was removed deliberately: several simultaneous requests make
    repositories such as Europe PMC answer with a throttle page, which is
    indistinguishable from a missing PDF. One at a time is slower and reliable.
    """

    updated = pyqtSignal(object)     # Article, whenever its state changes
    progress = pyqtSignal(int, int)  # completed, total

    def __init__(self, pool: QThreadPool, library: Library, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = pool
        self._library = library
        self._downloader = PDFDownloader()
        self._queue: list[Article] = []
        self._active = 0
        self._completed = 0
        self._total = 0

    def enqueue(self, articles: list[Article]) -> None:
        added = 0
        for article in articles:
            if article.state in (DownloadState.DONE, DownloadState.QUEUED, DownloadState.DOWNLOADING):
                continue
            if not article.pdf_candidates:
                continue
            article.state = DownloadState.QUEUED
            self.updated.emit(article)
            self._queue.append(article)
            added += 1
        if added:
            self._total += added
            self.progress.emit(self._completed, self._total)
            self._pump()

    def _pump(self) -> None:
        # One in flight, always. Not a tunable — see the class docstring.
        if self._active or not self._queue:
            return
        article = self._queue.pop(0)
        self._active = 1
        article.state = DownloadState.DOWNLOADING
        self.updated.emit(article)
        task = Task(self._downloader.download, article)
        task.signals.done.connect(self._on_done)
        task.signals.failed.connect(lambda msg, a=article: self._on_failed(a, msg))
        self._pool.start(task)

    def _on_done(self, article: object) -> None:
        assert isinstance(article, Article)
        article.state = DownloadState.DONE if article.pdf_path else DownloadState.FAILED
        self._finish(article)

    def _on_failed(self, article: Article, message: str) -> None:
        article.state = DownloadState.FAILED
        article.error = message
        self._finish(article)

    def _finish(self, article: Article) -> None:
        self._active = 0
        self._completed += 1
        self._library.upsert(article)
        self.updated.emit(article)
        self.progress.emit(self._completed, self._total)
        self._pump()
