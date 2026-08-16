"""OpenAlex — broad coverage plus a direct open-access PDF link on most records.

Two reasons it earns its place: roughly a tenth of its hits are in journals
Europe PMC does not index, and the majority of records carry an OA PDF URL,
which feeds the downloader even for articles the other sources already found.
"""
from __future__ import annotations

import re

from medref.core.config import settings
from medref.core.http import make_client
from medref.domain.article import Article
from medref.domain.text import html_to_text
from medref.search.sources.base import SearchPage, SourceClient, YearRange

ENDPOINT = "https://api.openalex.org/works"

FIELDS = ",".join([
    "id", "doi", "title", "display_name", "publication_year", "type",
    "cited_by_count", "authorships", "primary_location", "best_oa_location",
    "open_access", "ids", "abstract_inverted_index",
])


def reconstruct_abstract(inverted: dict | None) -> str:
    """OpenAlex stores abstracts as {word: [positions]}; rebuild the sentence."""
    if not inverted:
        return ""
    positions: list[tuple[int, str]] = []
    for word, spots in inverted.items():
        for spot in spots or []:
            positions.append((spot, word))
    if not positions:
        return ""
    positions.sort()
    text = html_to_text(" ".join(word for _, word in positions))
    # Joining on spaces leaves gaps before punctuation ("preventable ." ).
    return re.sub(r"\s+([,.;:!?%)\]])", r"\1", text)


class OpenAlexClient(SourceClient):
    name = "OpenAlex"
    hint = (
        "Wide coverage across publishers, and an open-access PDF link on most\n"
        "records — which improves the download rate even for articles the other\n"
        "sources already returned."
    )

    def search(
        self,
        query: str,
        cursor: str | None = None,
        limit: int = 25,
        years: YearRange | None = None,
    ) -> SearchPage:
        params = {
            "search": query,
            "per-page": min(limit, 200),
            "cursor": cursor or "*",     # cursor paging; '*' is the first page
            "select": FIELDS,
        }
        if settings.contact_email:
            params["mailto"] = settings.contact_email   # the polite pool
        if years is not None and years.is_set:
            filters = []
            if years.start:
                filters.append(f"from_publication_date:{years.start}-01-01")
            if years.end:
                filters.append(f"to_publication_date:{years.end}-12-31")
            params["filter"] = ",".join(filters)

        try:
            with make_client() as client:
                res = client.get(ENDPOINT, params=params)
                if res.status_code == 429:
                    return SearchPage(error=f"{self.name}: rate limited, try again shortly")
                res.raise_for_status()
                payload = res.json()
        except Exception as exc:  # noqa: BLE001
            return SearchPage(error=f"{self.name}: {exc}")

        works = payload.get("results", []) or []
        meta = payload.get("meta", {}) or {}
        next_cursor = meta.get("next_cursor")
        if not works:
            next_cursor = None
        return SearchPage(
            articles=[self._parse(w) for w in works],
            cursor=next_cursor,
            total=meta.get("count"),
        )

    def _parse(self, work: dict) -> Article:
        ids = work.get("ids", {}) or {}
        location = work.get("primary_location") or {}
        source = (location.get("source") or {}) if isinstance(location, dict) else {}

        article = Article(
            title=html_to_text(work.get("title") or work.get("display_name") or ""),
            authors=[
                (a.get("author") or {}).get("display_name", "")
                for a in work.get("authorships", []) or []
                if (a.get("author") or {}).get("display_name")
            ],
            journal=source.get("display_name", "") or "",
            year=self._year(work.get("publication_year")),
            abstract=reconstruct_abstract(work.get("abstract_inverted_index")),
            doi=(work.get("doi") or "").replace("https://doi.org/", ""),
            pmid=str(ids.get("pmid", "") or "").rsplit("/", 1)[-1],
            pmcid=str(ids.get("pmcid", "") or "").rsplit("/", 1)[-1],
            cited_by=work.get("cited_by_count"),
            # OpenAlex's own record type feeds the conference/editorial filter.
            pub_types=[work.get("type")] if work.get("type") else [],
            sources={self.name},
        )

        best = work.get("best_oa_location") or {}
        open_access = work.get("open_access") or {}
        article.add_candidates(
            best.get("pdf_url", "") or "",
            open_access.get("oa_url", "") or "",
            (location.get("pdf_url", "") or "") if isinstance(location, dict) else "",
        )
        return article
