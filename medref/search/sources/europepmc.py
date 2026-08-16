"""Europe PMC — broad biomedical coverage and the best direct-PDF yield."""
from __future__ import annotations

from medref.domain.article import Article
from medref.domain.text import html_to_text
from medref.core.http import make_client
from medref.search.sources.base import SearchPage, SourceClient, YearRange

ENDPOINT = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


class EuropePMCClient(SourceClient):
    name = "EuropePMC"

    def search(
        self,
        query: str,
        cursor: str | None = None,
        limit: int = 25,
        years: YearRange | None = None,
    ) -> SearchPage:
        if years is not None and years.is_set:
            # Europe PMC takes the range inside the query; '*' is its open bound.
            low = years.start or "*"
            high = years.end or "*"
            query = f"({query}) AND (PUB_YEAR:[{low} TO {high}])"
        params = {
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": limit,
            "cursorMark": cursor or "*",
        }
        try:
            with make_client() as client:
                res = client.get(ENDPOINT, params=params)
                res.raise_for_status()
                payload = res.json()
        except Exception as exc:  # noqa: BLE001
            return SearchPage(error=f"{self.name}: {exc}")

        results = payload.get("resultList", {}).get("result", []) or []
        articles = [self._parse(item) for item in results]

        next_cursor = payload.get("nextCursorMark")
        # Europe PMC echoes the same cursor back once the result set is exhausted.
        if not results or next_cursor == (cursor or "*"):
            next_cursor = None

        return SearchPage(articles=articles, cursor=next_cursor, total=payload.get("hitCount"))

    def _parse(self, item: dict) -> Article:
        authors = [
            a.get("fullName") or a.get("lastName") or ""
            for a in (item.get("authorList", {}) or {}).get("author", []) or []
        ]
        if not authors and item.get("authorString"):
            authors = [name.strip() for name in item["authorString"].split(",") if name.strip()]

        article = Article(
            title=html_to_text(item.get("title") or "").rstrip("."),
            authors=[a for a in authors if a],
            journal=(item.get("journalInfo", {}) or {}).get("journal", {}).get("title", "")
            or item.get("journalTitle", ""),
            year=self._year(item.get("pubYear")),
            abstract=html_to_text(item.get("abstractText", "") or ""),
            doi=item.get("doi", "") or "",
            pmid=item.get("pmid", "") or "",
            pmcid=item.get("pmcid", "") or "",
            cited_by=item.get("citedByCount"),
            pub_types=[
                str(t) for t in (item.get("pubTypeList", {}) or {}).get("pubType", []) or [] if t
            ],
            sources={self.name},
        )

        for group in (item.get("fullTextUrlList", {}) or {}).get("fullTextUrl", []) or []:
            if group.get("documentStyle") == "pdf" and group.get("url"):
                article.add_candidates(group["url"])
        if article.pmcid:
            article.add_candidates(f"https://europepmc.org/articles/{article.pmcid}?pdf=render")
        return article
