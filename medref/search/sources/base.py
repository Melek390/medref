"""Common interface every literature source implements."""
from __future__ import annotations

from dataclasses import dataclass, field

from medref.domain.article import Article


@dataclass(frozen=True)
class YearRange:
    """Publication-year filter. Either bound may be None (open-ended)."""

    start: int | None = None
    end: int | None = None

    @property
    def is_set(self) -> bool:
        return self.start is not None or self.end is not None

    def describe(self) -> str:
        if not self.is_set:
            return "all years"
        if self.start is not None and self.end is not None:
            return f"{self.start}–{self.end}"
        if self.start is not None:
            return f"{self.start} onwards"
        return f"up to {self.end}"


@dataclass
class SearchPage:
    articles: list[Article] = field(default_factory=list)
    cursor: str | None = None   # opaque; None means "no more pages"
    total: int | None = None
    error: str = ""


class SourceClient:
    """Subclasses implement `search`. `cursor=None` means "first page"."""

    name: str = "source"
    default_enabled: bool = True
    hint: str = ""

    def search(
        self,
        query: str,
        cursor: str | None = None,
        limit: int = 25,
        years: YearRange | None = None,
    ) -> SearchPage:
        raise NotImplementedError

    @staticmethod
    def _year(value: object) -> int | None:
        try:
            return int(str(value)[:4])
        except (TypeError, ValueError):
            return None
