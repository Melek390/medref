"""Semantic Scholar — citation counts and a direct open-access PDF field."""
from __future__ import annotations

from medref.core.config import settings
from medref.domain.article import Article
from medref.domain.text import html_to_text
from medref.core.http import make_client
from medref.search.sources.base import SearchPage, SourceClient, YearRange

ENDPOINT = "https://api.semanticscholar.org/graph/v1/paper/search"
FIELDS = "title,abstract,year,venue,authors,externalIds,openAccessPdf,citationCount"


class SemanticScholarClient(SourceClient):
    name = "SemanticScholar"
    # The unauthenticated endpoint throttles hard (frequent 429s), so this one is
    # opt-in until a free API key is configured.
    default_enabled = bool(settings.semantic_scholar_api_key)
    hint = (
        "Adds citation counts and extra open-access PDF links.\n"
        "Without a free API key this endpoint is heavily rate-limited — "
        "request one at semanticscholar.org/product/api and set "
        "SEMANTIC_SCHOLAR_API_KEY in .env."
    )

    def search(
        self,
        query: str,
        cursor: str | None = None,
        limit: int = 25,
        years: YearRange | None = None,
    ) -> SearchPage:
        offset = int(cursor or 0)
        params = {"query": query, "offset": offset, "limit": limit, "fields": FIELDS}
        if years is not None and years.is_set:
            # Documented form: "2020-2025", "2020-" or "-2025".
            params["year"] = f"{years.start or ''}-{years.end or ''}"
        headers = {}
        if settings.semantic_scholar_api_key:
            headers["x-api-key"] = settings.semantic_scholar_api_key

        try:
            with make_client() as client:
                res = client.get(ENDPOINT, params=params, headers=headers)
                if res.status_code == 429:
                    return SearchPage(error=f"{self.name}: rate limited, try again shortly")
                res.raise_for_status()
                payload = res.json()
        except Exception as exc:  # noqa: BLE001
            return SearchPage(error=f"{self.name}: {exc}")

        data = payload.get("data", []) or []
        articles = [self._parse(item) for item in data]
        next_offset = payload.get("next")
        cursor_out = str(next_offset) if next_offset is not None else None
        return SearchPage(articles=articles, cursor=cursor_out, total=payload.get("total"))

    def _parse(self, item: dict) -> Article:
        ids = item.get("externalIds") or {}
        article = Article(
            title=html_to_text(item.get("title") or ""),
            authors=[a.get("name", "") for a in item.get("authors", []) or [] if a.get("name")],
            journal=item.get("venue", "") or "",
            year=self._year(item.get("year")),
            abstract=html_to_text(item.get("abstract") or ""),
            doi=(ids.get("DOI") or "").strip(),
            pmid=str(ids.get("PubMed") or "").strip(),
            pmcid=str(ids.get("PubMedCentral") or "").strip(),
            cited_by=item.get("citationCount"),
            sources={self.name},
        )
        if article.pmcid and not article.pmcid.upper().startswith("PMC"):
            article.pmcid = f"PMC{article.pmcid}"
        oa = item.get("openAccessPdf") or {}
        article.add_candidates(oa.get("url", ""))
        return article
