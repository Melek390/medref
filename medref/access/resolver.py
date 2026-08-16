"""Finds a legal free PDF for an article, cascading through open-access sources.

Order: candidates the search sources already gave us -> PubMed Central (via the
PMC id) -> Unpaywall (needs a contact email) -> CORE repositories (needs an API
key). Anything still without a candidate is reported as paywalled, and the UI
offers assisted-access actions instead.
"""
from __future__ import annotations

from medref.core.config import settings
from medref.core.http import make_client
from medref.core.logging import get_logger
from medref.domain.article import Article, DownloadState
from medref.search.sources.core import pdf_links

UNPAYWALL = "https://api.unpaywall.org/v2"
CORE_SEARCH = "https://api.core.ac.uk/v3/search/works"
log = get_logger("resolver")


class OAResolver:
    def resolve(self, article: Article) -> Article:
        # Never downgrade an article we already have on disk.
        if article.state is DownloadState.DONE:
            return article

        if article.pmcid:
            article.add_candidates(
                f"https://europepmc.org/articles/{article.pmcid}?pdf=render",
                f"https://www.ncbi.nlm.nih.gov/pmc/articles/{article.pmcid}/pdf/",
            )

        if article.doi and settings.contact_email:
            article.add_candidates(*self._unpaywall(article.doi))

        # Repository copies last: they are the fallback when the publisher and
        # PMC have nothing, and the lookup costs a request per article.
        if article.doi and settings.core_api_key and not article.pdf_candidates:
            article.add_candidates(*self._core(article.doi))

        if article.state in (DownloadState.UNKNOWN, DownloadState.PAYWALLED, DownloadState.AVAILABLE):
            article.state = DownloadState.AVAILABLE if article.pdf_candidates else DownloadState.PAYWALLED
        return article

    def _core(self, doi: str) -> list[str]:
        """Ask CORE whether a repository holds a full-text copy of this DOI."""
        try:
            with make_client() as client:
                res = client.get(
                    CORE_SEARCH,
                    params={"q": f'doi:"{doi}"', "limit": 3},
                    headers={"Authorization": f"Bearer {settings.core_api_key}"},
                )
                if res.status_code != 200:
                    log.info("CORE lookup for %s: HTTP %s", doi, res.status_code)
                    return []
                records = res.json().get("results") or []
        except Exception as exc:  # noqa: BLE001 - resolver failures are never fatal
            log.info("CORE lookup for %s failed: %s", doi, exc)
            return []

        urls: list[str] = []
        for record in records:
            if isinstance(record, dict):
                urls.extend(pdf_links(record))
        return urls

    def _unpaywall(self, doi: str) -> list[str]:
        try:
            with make_client() as client:
                res = client.get(f"{UNPAYWALL}/{doi}", params={"email": settings.contact_email})
                if res.status_code != 200:
                    return []
                payload = res.json()
        except Exception:  # noqa: BLE001 - resolver failures are never fatal
            return []

        urls: list[str] = []
        best = payload.get("best_oa_location") or {}
        for location in [best, *(payload.get("oa_locations") or [])]:
            for field_name in ("url_for_pdf", "url"):
                url = (location or {}).get(field_name)
                if url and url not in urls:
                    urls.append(url)
        return urls
