from medref.search.sources.base import SearchPage, SourceClient, YearRange
from medref.search.sources.core import CoreClient
from medref.search.sources.europepmc import EuropePMCClient
from medref.search.sources.openalex import OpenAlexClient
from medref.search.sources.pubmed import PubMedClient
from medref.search.sources.semanticscholar import SemanticScholarClient

#: Order here is the order shown in the Sources box.
ALL_SOURCES: list[type[SourceClient]] = [
    PubMedClient,
    EuropePMCClient,
    OpenAlexClient,
    CoreClient,
    SemanticScholarClient,
]

__all__ = [
    "ALL_SOURCES",
    "CoreClient",
    "EuropePMCClient",
    "OpenAlexClient",
    "PubMedClient",
    "SearchPage",
    "SemanticScholarClient",
    "SourceClient",
    "YearRange",
]
