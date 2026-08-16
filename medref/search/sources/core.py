"""CORE — full text aggregated from open-access repositories.

Its value is the repository copy: an author-deposited PDF often exists for a
paper the publisher paywalls. Requires a free API key from
https://core.ac.uk/services/api — without one CORE drops the request entirely
(it does not even answer 401), so the source stays switched off until a key is
configured.

The response shape below follows CORE's documented v3 API but could not be
verified here without a key, so every field is read defensively and the keys of
the first record are written to the log on first use.
"""
from __future__ import annotations

from medref.core.config import settings
from medref.core.http import make_client
from medref.core.logging import get_logger
from medref.domain.article import Article
from medref.domain.text import html_to_text
from medref.search.sources.base import SearchPage, SourceClient, YearRange

ENDPOINT = "https://api.core.ac.uk/v3/search/works"
log = get_logger("core")

_shape_logged = False


def pdf_links(record: dict) -> list[str]:
    """Every plausible full-text link on a CORE record, best first."""
    urls: list[str] = []

    def add(value: object) -> None:
        if isinstance(value, str) and value.startswith("http") and value not in urls:
            urls.append(value)

    add(record.get("downloadUrl"))
    add(record.get("fullTextIdentifier"))
    for url in record.get("sourceFulltextUrls") or []:
        add(url)
    for link in record.get("links") or []:
        if isinstance(link, dict) and str(link.get("type", "")).lower() in {
            "download", "reader", "fulltext",
        }:
            add(link.get("url"))
    return urls


class CoreClient(SourceClient):
    name = "CORE"
    default_enabled = bool(settings.core_api_key)
    hint = (
        "Open-access full text aggregated from university repositories — often\n"
        "has an author-deposited PDF where the publisher paywalls the paper.\n"
        "Needs a free API key: core.ac.uk/services/api, then paste it into\n"
        "Settings → API keys."
    )

    def search(
        self,
        query: str,
        cursor: str | None = None,
        limit: int = 25,
        years: YearRange | None = None,
    ) -> SearchPage:
        if not settings.core_api_key:
            return SearchPage(error=f"{self.name}: no API key configured (Settings → API keys)")

        offset = int(cursor or 0)
        # CORE understands the same field:value / AND / OR shape as Lucene.
        full_query = query
        if years is not None and years.is_set:
            low = years.start or 1800
            high = years.end or 3000
            full_query = f"({query}) AND yearPublished>={low} AND yearPublished<={high}"

        try:
            with make_client() as client:
                res = client.get(
                    ENDPOINT,
                    params={"q": full_query, "limit": limit, "offset": offset},
                    headers={"Authorization": f"Bearer {settings.core_api_key}"},
                )
                if res.status_code in (401, 403):
                    return SearchPage(error=f"{self.name}: API key rejected ({res.status_code})")
                if res.status_code == 429:
                    return SearchPage(error=f"{self.name}: rate limited, try again shortly")
                res.raise_for_status()
                payload = res.json()
        except Exception as exc:  # noqa: BLE001
            return SearchPage(error=f"{self.name}: {exc}")

        records = payload.get("results") or []
        self._log_shape(records)

        total = payload.get("totalHits")
        next_offset = offset + limit
        cursor_out = str(next_offset) if records and (total is None or next_offset < total) else None
        return SearchPage(
            articles=[self._parse(r) for r in records if isinstance(r, dict)],
            cursor=cursor_out,
            total=total,
        )

    @staticmethod
    def _log_shape(records: list) -> None:
        """Record the real field names once, so the parser can be tightened."""
        global _shape_logged
        if not _shape_logged and records and isinstance(records[0], dict):
            _shape_logged = True
            log.info("CORE record fields: %s", sorted(records[0].keys()))

    def _parse(self, record: dict) -> Article:
        authors = []
        for author in record.get("authors") or []:
            if isinstance(author, dict):
                name = author.get("name") or ""
            else:
                name = str(author)
            if name:
                authors.append(name)

        journals = record.get("journals") or []
        journal = ""
        if journals and isinstance(journals[0], dict):
            journal = journals[0].get("title", "") or ""
        journal = journal or record.get("publisher", "") or ""

        identifiers = record.get("identifiers") or {}
        article = Article(
            title=html_to_text(record.get("title") or ""),
            authors=authors,
            journal=journal,
            year=self._year(record.get("yearPublished") or record.get("publishedDate")),
            abstract=html_to_text(record.get("abstract") or ""),
            doi=str(record.get("doi") or identifiers.get("doi") or "").replace(
                "https://doi.org/", ""
            ),
            pmid=str(identifiers.get("pubmedId") or "").strip(),
            sources={self.name},
        )
        article.add_candidates(*pdf_links(record))
        return article
