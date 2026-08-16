"""PDF fetching: try each candidate URL until one actually serves a PDF.

Failures are classified rather than lumped together, because they need
different responses: a throttled server should be retried, a publisher landing
page should not, and only "every candidate really has no PDF" means the paper
is genuinely unavailable.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from medref.core.config import settings
from medref.core.logging import get_logger
from medref.domain.article import Article
from medref.core.http import make_client

log = get_logger("downloads")

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (1.5, 4.0)


class Outcome(str, Enum):
    OK = "ok"
    BUSY = "busy"            # 429/5xx — the server is throttling us, retry
    NOT_PDF = "not_pdf"      # a landing/paywall page, retrying will not help
    FORBIDDEN = "forbidden"  # 401/403 — publisher blocks automated download
    MISSING = "missing"      # 404/410
    NETWORK = "network"      # timeout, DNS, connection reset — retry


RETRYABLE = {Outcome.BUSY, Outcome.NETWORK}

#: Short, plain-language explanation per outcome, worst-case first.
FRIENDLY = {
    Outcome.FORBIDDEN: "The publisher blocks automatic downloads for this paper.",
    Outcome.BUSY: "The server was busy and turned the download away. Try again shortly.",
    Outcome.NETWORK: "Could not reach the server. Check your connection and try again.",
    Outcome.MISSING: "The open-access link for this paper is no longer valid.",
    Outcome.NOT_PDF: "The open-access link leads to a web page, not a PDF file.",
}


def safe_filename(article: Article) -> str:
    author = (article.first_author or "Unknown").split()[0]
    year = article.year or "n.d."
    words = [w for w in re.findall(r"[A-Za-z0-9]+", article.title)][:8]
    title = "-".join(words) or "untitled"
    name = f"{author}_{year}_{title}"
    name = _UNSAFE.sub("_", name)[:120]
    return f"{name}.pdf"


@dataclass
class Attempt:
    url: str
    outcome: Outcome
    detail: str = ""


class PDFDownloader:
    """Streams a candidate to disk and verifies it is really a PDF.

    Many 'PDF' links return an HTML paywall or cookie-wall page with a 200
    status, so the magic-byte check is what makes this reliable.
    """

    def download(self, article: Article) -> Article:
        target_dir: Path = settings.pdf_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        destination = target_dir / safe_filename(article)

        if destination.exists() and destination.stat().st_size > 0:
            article.pdf_path = str(destination)
            article.error = ""
            return article

        attempts: list[Attempt] = []
        for attempt_number in range(1, MAX_ATTEMPTS + 1):
            retryable_seen = False
            for url in article.pdf_candidates:
                outcome, detail = self._fetch(url, destination)
                attempts.append(Attempt(url, outcome, detail))
                if outcome is Outcome.OK:
                    article.pdf_url = url
                    article.pdf_path = str(destination)
                    article.error = ""
                    log.info("downloaded %s -> %s", url, destination.name)
                    return article
                log.info("candidate rejected (%s) %s %s", outcome.value, url, detail)
                retryable_seen |= outcome in RETRYABLE

            # Only worth another pass if something was transient.
            if not retryable_seen or attempt_number == MAX_ATTEMPTS:
                break
            delay = BACKOFF_SECONDS[min(attempt_number - 1, len(BACKOFF_SECONDS) - 1)]
            log.info("retrying %r in %.1fs (attempt %d)", article.title[:60], delay, attempt_number + 1)
            time.sleep(delay)

        article.error = self._explain(attempts)
        log.warning("download failed for %r: %s", article.title[:60], article.error)
        return article

    # ------------------------------------------------------------------

    @staticmethod
    def _explain(attempts: list[Attempt]) -> str:
        """One plain sentence describing the most actionable failure seen."""
        if not attempts:
            return "No open-access copy was found for this paper."
        seen = {a.outcome for a in attempts}
        for outcome in (
            Outcome.BUSY,
            Outcome.NETWORK,
            Outcome.FORBIDDEN,
            Outcome.MISSING,
            Outcome.NOT_PDF,
        ):
            if outcome in seen:
                return FRIENDLY[outcome]
        return "No open-access copy was found for this paper."

    def _fetch(self, url: str, destination: Path) -> tuple[Outcome, str]:
        temp = destination.with_suffix(".part")
        try:
            with make_client() as client:
                with client.stream("GET", url) as response:
                    status = response.status_code
                    if status in (401, 403):
                        return Outcome.FORBIDDEN, f"HTTP {status}"
                    if status in (404, 410):
                        return Outcome.MISSING, f"HTTP {status}"
                    if status == 429 or status >= 500:
                        return Outcome.BUSY, f"HTTP {status}"
                    if status != 200:
                        return Outcome.NOT_PDF, f"HTTP {status}"
                    if "html" in response.headers.get("content-type", "").lower():
                        return Outcome.NOT_PDF, "served HTML"

                    started = False
                    with temp.open("wb") as handle:
                        for chunk in response.iter_bytes(chunk_size=65536):
                            if not started:
                                # Reject paywall/interstitial pages served with a 200.
                                if not chunk.lstrip()[:5].startswith(b"%PDF"):
                                    return Outcome.NOT_PDF, "no %PDF header"
                                started = True
                            handle.write(chunk)
                    if not started or temp.stat().st_size == 0:
                        return Outcome.NOT_PDF, "empty response"

            temp.replace(destination)   # atomic; only complete files land at the final path
            temp = None                 # consumed, nothing to clean up
            return Outcome.OK, ""
        except Exception as exc:  # noqa: BLE001
            return Outcome.NETWORK, f"{type(exc).__name__}: {exc}"
        finally:
            # A part file must never survive a failure, however we left the block.
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
