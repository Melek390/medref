"""Headless check of the non-GUI layers: sources, dedup, OA resolution, download.

Run: .venv\\Scripts\\python.exe smoke_test.py
"""
from __future__ import annotations

from medref.access import OAResolver, PDFDownloader
from medref.domain import Article, DownloadState
from medref.search import ALL_SOURCES, KeywordService

TOPIC = "early mobilisation ICU acquired weakness mechanical ventilation"


def main() -> None:
    print("=" * 70)
    print("1. Keyword service")
    plan = KeywordService().generate(TOPIC)
    print(f"   llm={plan.generated_by_llm}  error={plan.error or 'none'}")
    print(f"   pubmed_query : {plan.pubmed_query[:150]}")
    print(f"   epmc_query   : {plan.europepmc_query}")

    print("=" * 70)
    print("2. Sources")
    merged: dict[str, Article] = {}
    for source_cls in ALL_SOURCES:
        client = source_cls()
        query = plan.pubmed_query if client.name == "PubMed" else plan.europepmc_query
        page = client.search(query, None, 5)
        print(f"   {client.name:<16} {len(page.articles)} results  total={page.total}  "
              f"cursor={str(page.cursor)[:20]}  {page.error}")
        for article in page.articles:
            if article.key in merged:
                merged[article.key].merge(article)
            else:
                merged[article.key] = article

    print(f"   -> {len(merged)} unique articles after dedup")
    for article in list(merged.values())[:3]:
        print(f"      · {article.title[:70]}  [{', '.join(sorted(article.sources))}]")

    print("=" * 70)
    print("3. OA resolution")
    resolver = OAResolver()
    resolved = [resolver.resolve(a) for a in list(merged.values())[:8]]
    available = [a for a in resolved if a.state is DownloadState.AVAILABLE]
    print(f"   {len(available)}/{len(resolved)} have an open-access candidate")

    print("=" * 70)
    print("4. Download (first available)")
    if available:
        article = PDFDownloader().download(available[0])
        if article.pdf_path:
            print(f"   OK  {article.pdf_path}")
        else:
            print(f"   no PDF served: {article.error}")
    else:
        print("   skipped — nothing available")
    print("=" * 70)


if __name__ == "__main__":
    main()
