"""Pure data and rules. No Qt, no network, no database."""
from medref.domain.article import NON_ARTICLE_TYPES, Article, DownloadState
from medref.domain.text import html_to_text, normalise_title

__all__ = [
    "NON_ARTICLE_TYPES",
    "Article",
    "DownloadState",
    "html_to_text",
    "normalise_title",
]
