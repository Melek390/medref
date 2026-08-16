"""PubMed via NCBI E-utilities: esearch for IDs, efetch for the records."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from medref.core.config import settings
from medref.domain.article import Article
from medref.domain.text import html_to_text
from medref.core.http import make_client
from medref.search.sources.base import SearchPage, SourceClient, YearRange

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


class PubMedClient(SourceClient):
    name = "PubMed"

    def search(
        self,
        query: str,
        cursor: str | None = None,
        limit: int = 25,
        years: YearRange | None = None,
    ) -> SearchPage:
        start = int(cursor or 0)
        params = {
            "db": "pubmed",
            "term": query,
            "retmode": "json",
            "retstart": start,
            "retmax": limit,
            "sort": "relevance",
        }
        if years is not None and years.is_set:
            # E-utilities needs both bounds, so open ends get sentinel values.
            params["datetype"] = "pdat"          # date of publication
            params["mindate"] = str(years.start or 1800)
            params["maxdate"] = str(years.end or 3000)
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key

        try:
            with make_client() as client:
                res = client.get(f"{EUTILS}/esearch.fcgi", params=params)
                res.raise_for_status()
                payload = res.json().get("esearchresult", {})
                ids = payload.get("idlist", []) or []
                total = int(payload.get("count", 0) or 0)
                if not ids:
                    return SearchPage(articles=[], cursor=None, total=total)
                articles = self._fetch_details(client, ids)
        except Exception as exc:  # noqa: BLE001 - surfaced in the UI, never fatal
            return SearchPage(error=f"{self.name}: {exc}")

        next_cursor = str(start + limit) if start + limit < total else None
        return SearchPage(articles=articles, cursor=next_cursor, total=total)

    # ------------------------------------------------------------------

    def _fetch_details(self, client, ids: list[str]) -> list[Article]:
        params = {"db": "pubmed", "id": ",".join(ids), "retmode": "xml"}
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key
        res = client.get(f"{EUTILS}/efetch.fcgi", params=params)
        res.raise_for_status()
        root = ET.fromstring(res.content)

        articles: list[Article] = []
        for node in root.findall(".//PubmedArticle"):
            article = self._parse(node)
            if article is not None:
                articles.append(article)
        return articles

    def _parse(self, node: ET.Element) -> Article | None:
        citation = node.find("MedlineCitation")
        if citation is None:
            return None
        art = citation.find("Article")
        if art is None:
            return None

        title_node = art.find("ArticleTitle")
        title = html_to_text("".join(title_node.itertext())) if title_node is not None else ""

        # Abstract may be split into labelled sections.
        parts: list[str] = []
        for chunk in art.findall(".//Abstract/AbstractText"):
            label = chunk.get("Label")
            text = html_to_text("".join(chunk.itertext()))
            parts.append(f"{label}\n{text}" if label else text)
        abstract = "\n\n".join(p for p in parts if p)

        authors: list[str] = []
        for author in art.findall(".//AuthorList/Author"):
            last = author.findtext("LastName") or ""
            initials = author.findtext("Initials") or ""
            collective = author.findtext("CollectiveName")
            if last:
                authors.append(f"{last} {initials}".strip())
            elif collective:
                authors.append(collective.strip())

        journal = art.findtext(".//Journal/ISOAbbreviation") or art.findtext(".//Journal/Title") or ""
        year = self._year(
            art.findtext(".//Journal/JournalIssue/PubDate/Year")
            or art.findtext(".//Journal/JournalIssue/PubDate/MedlineDate")
        )

        pmid = citation.findtext("PMID") or ""
        doi = pmcid = ""
        for ident in node.findall(".//ArticleIdList/ArticleId"):
            id_type = ident.get("IdType")
            value = (ident.text or "").strip()
            if id_type == "doi":
                doi = value
            elif id_type == "pmc":
                pmcid = value

        pub_types = [
            (node_type.text or "").strip()
            for node_type in art.findall(".//PublicationTypeList/PublicationType")
            if (node_type.text or "").strip()
        ]

        article = Article(
            title=title,
            authors=authors,
            journal=journal,
            year=year,
            abstract=abstract,
            doi=doi,
            pmid=pmid,
            pmcid=pmcid,
            pub_types=pub_types,
            sources={self.name},
        )
        if pmcid:
            article.add_candidates(f"https://europepmc.org/articles/{pmcid}?pdf=render")
        return article
