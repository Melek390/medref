"""SQLite persistence so a library survives across sessions.

A connection is opened per operation: the app touches the database from worker
threads, and short-lived connections avoid SQLite's cross-thread restrictions.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from medref.core.config import settings
from medref.domain.article import Article, DownloadState
from medref.domain.text import html_to_text

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    key            TEXT PRIMARY KEY,
    title          TEXT NOT NULL DEFAULT '',
    authors        TEXT NOT NULL DEFAULT '[]',
    journal        TEXT NOT NULL DEFAULT '',
    year           INTEGER,
    abstract       TEXT NOT NULL DEFAULT '',
    doi            TEXT NOT NULL DEFAULT '',
    pmid           TEXT NOT NULL DEFAULT '',
    pmcid          TEXT NOT NULL DEFAULT '',
    cited_by       INTEGER,
    sources        TEXT NOT NULL DEFAULT '[]',
    pdf_candidates TEXT NOT NULL DEFAULT '[]',
    pdf_url        TEXT NOT NULL DEFAULT '',
    pdf_path       TEXT NOT NULL DEFAULT '',
    state          TEXT NOT NULL DEFAULT 'unknown',
    starred        INTEGER NOT NULL DEFAULT 0,
    updated_at     TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS searches (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    topic      TEXT NOT NULL DEFAULT '',
    plan       TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT ''
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Library:
    def __init__(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Add columns introduced after a database was first created."""
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(articles)")}
        if "starred" not in existing:
            conn.execute("ALTER TABLE articles ADD COLUMN starred INTEGER NOT NULL DEFAULT 0")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(settings.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    # ---------- articles ----------

    def upsert(self, article: Article) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO articles (key, title, authors, journal, year, abstract, doi, pmid,
                                      pmcid, cited_by, sources, pdf_candidates, pdf_url, pdf_path,
                                      state, starred, updated_at)
                VALUES (:key, :title, :authors, :journal, :year, :abstract, :doi, :pmid,
                        :pmcid, :cited_by, :sources, :pdf_candidates, :pdf_url, :pdf_path,
                        :state, :starred, :updated_at)
                ON CONFLICT(key) DO UPDATE SET
                    title=excluded.title, authors=excluded.authors, journal=excluded.journal,
                    year=excluded.year, abstract=excluded.abstract, doi=excluded.doi,
                    pmid=excluded.pmid, pmcid=excluded.pmcid, cited_by=excluded.cited_by,
                    sources=excluded.sources, pdf_candidates=excluded.pdf_candidates,
                    pdf_url=excluded.pdf_url, pdf_path=excluded.pdf_path,
                    state=excluded.state, starred=excluded.starred,
                    updated_at=excluded.updated_at
                """,
                self._to_row(article),
            )

    def upsert_many(self, articles: list[Article]) -> None:
        for article in articles:
            self.upsert(article)

    def load_all(self) -> list[Article]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM articles ORDER BY updated_at DESC").fetchall()
        return [self._from_row(row) for row in rows]

    def starred(self) -> list[Article]:
        """Everything the user has starred — their personal library."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM articles WHERE starred = 1 ORDER BY updated_at DESC"
            ).fetchall()
        return [self._from_row(row) for row in rows]

    def starred_keys(self) -> set[str]:
        """Keys of everything in the library, to re-mark fresh search results."""
        with self._connect() as conn:
            rows = conn.execute("SELECT key FROM articles WHERE starred = 1").fetchall()
        return {row["key"] for row in rows}

    def set_starred(self, article: Article) -> None:
        """Persist just the star, without rewriting the rest of the record."""
        self.upsert(article)

    def known_states(self) -> dict[str, tuple[str, str]]:
        """key -> (state, pdf_path); used to re-apply download status to fresh results."""
        with self._connect() as conn:
            rows = conn.execute("SELECT key, state, pdf_path FROM articles").fetchall()
        return {row["key"]: (row["state"], row["pdf_path"]) for row in rows}

    # ---------- searches ----------

    def record_search(self, topic: str, plan: dict) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO searches (topic, plan, created_at) VALUES (?, ?, ?)",
                (topic, json.dumps(plan, ensure_ascii=False), _now()),
            )

    # ---------- mapping ----------

    @staticmethod
    def _to_row(article: Article) -> dict:
        return {
            "key": article.key,
            "title": article.title,
            "authors": json.dumps(article.authors, ensure_ascii=False),
            "journal": article.journal,
            "year": article.year,
            "abstract": article.abstract,
            "doi": article.doi,
            "pmid": article.pmid,
            "pmcid": article.pmcid,
            "cited_by": article.cited_by,
            "sources": json.dumps(sorted(article.sources), ensure_ascii=False),
            "pdf_candidates": json.dumps(article.pdf_candidates, ensure_ascii=False),
            "pdf_url": article.pdf_url,
            "pdf_path": article.pdf_path,
            "state": article.state.value,
            "starred": int(article.starred),
            "updated_at": _now(),
        }

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Article:
        try:
            state = DownloadState(row["state"])
        except ValueError:
            state = DownloadState.UNKNOWN
        # A file recorded as downloaded but deleted from disk should not stay "done".
        return Article(
            # Sanitised on load too, so rows saved before HTML stripping existed
            # do not keep showing markup.
            title=html_to_text(row["title"]),
            authors=json.loads(row["authors"]),
            journal=row["journal"],
            year=row["year"],
            abstract=html_to_text(row["abstract"]),
            doi=row["doi"],
            pmid=row["pmid"],
            pmcid=row["pmcid"],
            cited_by=row["cited_by"],
            sources=set(json.loads(row["sources"])),
            pdf_candidates=json.loads(row["pdf_candidates"]),
            pdf_url=row["pdf_url"],
            pdf_path=row["pdf_path"],
            state=state,
            starred=bool(row["starred"]) if "starred" in row.keys() else False,
        )
