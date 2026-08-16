"""The shared HTTP client.

Lives in `core` rather than inside one feature package because search, MeSH
validation and PDF downloading all need the same politely-identified client.
"""
from __future__ import annotations

import httpx

from medref.core.config import USER_AGENT, settings


def make_client() -> httpx.Client:
    return httpx.Client(
        timeout=settings.http_timeout,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    )
