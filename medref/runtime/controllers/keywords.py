"""Runs the LLM strategy calls off the GUI thread."""
from __future__ import annotations

from PyQt6.QtCore import QObject, QThreadPool, pyqtSignal

from medref.runtime.tasks import Task
from medref.search.keywords import KeywordPlan, KeywordService

class KeywordController(QObject):
    ready = pyqtSignal(object)   # KeywordPlan
    busy = pyqtSignal(bool)

    def __init__(self, pool: QThreadPool, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = pool
        self._service = KeywordService()

    def generate(self, topic: str) -> None:
        self.busy.emit(True)
        task = Task(self._service.generate, topic)
        task.signals.done.connect(self._on_done)
        task.signals.failed.connect(self._on_failed)
        self._pool.start(task)

    def _on_done(self, plan: object) -> None:
        self.busy.emit(False)
        self.ready.emit(plan)

    def _on_failed(self, message: str) -> None:
        self.busy.emit(False)
        self.ready.emit(KeywordPlan(error=message))
