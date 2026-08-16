"""Fans a query out across every enabled source and paginates it."""
from __future__ import annotations

from PyQt6.QtCore import QObject, QThreadPool, pyqtSignal

from medref.core.config import settings
from medref.core.logging import get_logger
from medref.runtime.tasks import Task
from medref.search.keywords import KeywordPlan
from medref.search.sources import ALL_SOURCES, SearchPage, SourceClient, YearRange

log = get_logger("search")

class SearchController(QObject):
    """Fans a query out across sources in parallel, keeping one cursor per source."""

    page_ready = pyqtSignal(str, list)   # source name, list[Article]
    source_error = pyqtSignal(str)
    stats_changed = pyqtSignal(dict)     # source name -> total hits
    busy = pyqtSignal(bool)
    exhausted_changed = pyqtSignal(bool)  # True when no source has more pages
    fetch_progress = pyqtSignal(int, int)  # articles fetched, cap
    capped = pyqtSignal(int)               # emitted when the cap stops an auto-fetch

    def __init__(self, pool: QThreadPool, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = pool
        self._clients: dict[str, SourceClient] = {}
        self._cursors: dict[str, str | None] = {}
        self._totals: dict[str, int | None] = {}
        self._pending = 0
        self._plan: KeywordPlan | None = None
        self._years: YearRange | None = None
        self._first_page: set[str] = set()
        self._fetch_all = True
        self._stopped = False
        self._fetched = 0
        self._rounds = 0
        self._exclude_non_articles = True

    @property
    def has_more(self) -> bool:
        return any(cursor is not None for cursor in self._cursors.values())

    @property
    def is_running(self) -> bool:
        return self._pending > 0

    def start(
        self,
        plan: KeywordPlan,
        enabled_sources: list[str],
        years: YearRange | None = None,
        fetch_all: bool = True,
        exclude_non_articles: bool = True,
    ) -> None:
        self._plan = plan
        self._years = years
        self._fetch_all = fetch_all
        self._exclude_non_articles = exclude_non_articles
        self._stopped = False
        self._fetched = 0
        self._rounds = 0
        self._clients = {
            cls.name: cls() for cls in ALL_SOURCES if cls.name in enabled_sources
        }
        self._cursors = {name: None for name in self._clients}
        self._totals = {}
        self._first_page = set(self._clients)
        self._dispatch()

    def stop(self) -> None:
        """Stop auto-paging. In-flight pages still arrive and are kept."""
        self._stopped = True

    def load_more(self) -> None:
        """Manual continuation — also used to resume past the cap."""
        if self._plan is not None and self.has_more and not self.is_running:
            self._stopped = False
            self._fetched = 0     # give the user another full cap's worth
            self._rounds = 0
            self._dispatch()

    # ------------------------------------------------------------------

    def _query_for(self, source_name: str) -> str:
        """Each database gets the syntax it actually understands."""
        assert self._plan is not None
        plan = self._plan
        if source_name == "PubMed":
            return plan.pubmed_query or plan.europepmc_query
        if source_name == "EuropePMC":
            return plan.europepmc_query or plan.pubmed_query
        if source_name == "CORE":
            return plan.europepmc_query or plan.pubmed_query
        if source_name == "OpenAlex":
            # OpenAlex's `search` accepts quoted phrases and OR/AND, so it can
            # take the same shape as the Europe PMC query.
            return plan.europepmc_query or plan.pubmed_query
        # Semantic Scholar's search endpoint has no query language at all —
        # operators and field tags are treated as ordinary words.
        terms = [t for c in plan.concepts for t in c.plain_terms[:1]]
        return " ".join(terms[:5]) or " ".join(plan.keywords[:5])

    def _dispatch(self) -> None:
        targets = [
            name
            for name, cursor in self._cursors.items()
            if cursor is not None or name in self._first_page
        ]
        if not targets:
            self.busy.emit(False)
            self.exhausted_changed.emit(True)
            return

        self._rounds += 1
        self._pending = len(targets)
        self.busy.emit(True)
        for name in targets:
            client = self._clients[name]
            cursor = self._cursors[name]
            self._first_page.discard(name)
            task = Task(client.search, self._query_for(name), cursor, settings.page_size, self._years)
            task.signals.done.connect(lambda page, n=name: self._on_page(n, page))
            task.signals.failed.connect(lambda msg, n=name: self._on_page(n, SearchPage(error=f"{n}: {msg}")))
            self._pool.start(task)

    def _on_page(self, source_name: str, page: object) -> None:
        assert isinstance(page, SearchPage)
        if page.error:
            log.warning("%s error: %s", source_name, page.error)
            self.source_error.emit(page.error)
            self._cursors[source_name] = None
        else:
            self._cursors[source_name] = page.cursor
            self._totals[source_name] = page.total
            self._fetched += len(page.articles)
            articles = page.articles
            if self._exclude_non_articles:
                articles = [a for a in articles if a.is_research_article()]
            log.info(
                "%s page: total=%s fetched=%d kept=%d",
                source_name,
                page.total,
                len(page.articles),
                len(articles),
            )
            if articles:
                self.page_ready.emit(source_name, articles)
            self.stats_changed.emit(dict(self._totals))

        self._pending -= 1
        if self._pending > 0:
            return

        self.fetch_progress.emit(self._fetched, settings.max_auto_results)

        # A source can keep handing back a cursor while returning nothing;
        # the round guard stops that becoming an endless loop.
        max_rounds = max(1, settings.max_auto_results // settings.page_size) + 2
        if self._fetch_all and self.has_more and not self._stopped:
            if self._fetched >= settings.max_auto_results or self._rounds >= max_rounds:
                self.capped.emit(self._fetched)
            else:
                self._dispatch()
                return

        self.busy.emit(False)
        self.exhausted_changed.emit(not self.has_more)
