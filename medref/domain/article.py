"""The normalised article record every source produces."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from medref.domain.text import normalise_title


class DownloadState(str, Enum):
    UNKNOWN = "unknown"          # OA status not resolved yet
    AVAILABLE = "available"      # a PDF URL is known
    QUEUED = "queued"
    DOWNLOADING = "downloading"
    DONE = "done"
    FAILED = "failed"
    PAYWALLED = "paywalled"      # resolver found no legal free copy

    @property
    def label(self) -> str:
        return {
            DownloadState.UNKNOWN: "—",
            DownloadState.AVAILABLE: "PDF found",
            DownloadState.QUEUED: "Queued",
            DownloadState.DOWNLOADING: "Downloading…",
            DownloadState.DONE: "Downloaded",
            DownloadState.FAILED: "PDF not found",
            DownloadState.PAYWALLED: "PDF not found",
        }[self]


# Publication types that are not research articles. Databases index whole
# conference abstract books as single records ("E-Posters", "UEG Week 2025
# Poster Presentations"), which match almost any query because the record
# contains hundreds of unrelated abstracts.
NON_ARTICLE_TYPES = {
    "abstract",
    "conference proceedings",
    "congress",
    "calendar",
    "editorial",
    "comment",
    "published erratum",
    "erratum",
    "correction",
    "retraction of publication",
    "retracted publication",
    "news",
    "newspaper article",
    "biography",
    "bibliography",
    "directory",
    # OpenAlex record types that are not research articles
    "dataset",
    "paratext",
    "peer-review",
    "grant",
    "supplementary-materials",
    "reference-entry",
    "libguides",
    "standard",
}


@dataclass
class Article:
    title: str = ""
    authors: list[str] = field(default_factory=list)
    journal: str = ""
    year: int | None = None
    abstract: str = ""
    doi: str = ""
    pmid: str = ""
    pmcid: str = ""
    cited_by: int | None = None
    pub_types: list[str] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)
    # PDF candidates discovered by sources / the OA resolver, in preference order
    pdf_candidates: list[str] = field(default_factory=list)
    pdf_url: str = ""            # the candidate that actually served a PDF
    pdf_path: str = ""           # local file once downloaded
    state: DownloadState = DownloadState.UNKNOWN
    starred: bool = False        # kept in the user's personal library
    error: str = ""

    # ---------- identity ----------

    @property
    def key(self) -> str:
        """Stable identity used for de-duplication across sources."""
        if self.doi:
            return f"doi:{self.doi.lower()}"
        if self.pmid:
            return f"pmid:{self.pmid}"
        if self.pmcid:
            return f"pmcid:{self.pmcid}"
        return f"title:{normalise_title(self.title)}|{self.year or ''}"

    @property
    def first_author(self) -> str:
        return self.authors[0] if self.authors else ""

    @property
    def authors_display(self) -> str:
        if not self.authors:
            return ""
        if len(self.authors) <= 3:
            return ", ".join(self.authors)
        return f"{self.authors[0]} et al. (+{len(self.authors) - 1})"

    @property
    def doi_url(self) -> str:
        return f"https://doi.org/{self.doi}" if self.doi else ""

    @property
    def publisher_url(self) -> str:
        if self.doi:
            return self.doi_url
        if self.pmid:
            return f"https://pubmed.ncbi.nlm.nih.gov/{self.pmid}/"
        return ""

    def is_research_article(self) -> bool:
        """False for conference abstract books, editorials, errata and front matter.

        Two independent signals, because no single source provides both
        reliably: an explicit non-article publication type, or a record with
        neither authors nor an abstract (which is what front matter looks like).
        """
        if any(t.strip().lower() in NON_ARTICLE_TYPES for t in self.pub_types):
            return False
        if not self.authors and not self.abstract:
            return False
        return True

    def add_candidates(self, *urls: str) -> None:
        for url in urls:
            if url and url not in self.pdf_candidates:
                self.pdf_candidates.append(url)

    def merge(self, other: "Article") -> None:
        """Fold another source's record for the same paper into this one."""
        for name in ("title", "journal", "abstract", "doi", "pmid", "pmcid", "pdf_url", "pdf_path"):
            if not getattr(self, name) and getattr(other, name):
                setattr(self, name, getattr(other, name))
        if not self.authors:
            self.authors = list(other.authors)
        if self.year is None:
            self.year = other.year
        if self.cited_by is None:
            self.cited_by = other.cited_by
        for pub_type in other.pub_types:
            if pub_type not in self.pub_types:
                self.pub_types.append(pub_type)
        self.sources |= other.sources
        self.starred = self.starred or other.starred
        self.add_candidates(*other.pdf_candidates)
        # A more advanced state (e.g. DONE from the database) wins over UNKNOWN.
        if self.state is DownloadState.UNKNOWN and other.state is not DownloadState.UNKNOWN:
            self.state = other.state
