"""Text normalisation shared across sources. No I/O, no Qt."""
from __future__ import annotations

import re
from html import unescape


_WORD_RE = re.compile(r"[a-z0-9]+")
_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_OPEN_RE = re.compile(r"(?i)<(h[1-6]|p|div)\b[^>]*>")
_BLOCK_CLOSE_RE = re.compile(r"(?i)</(h[1-6])\s*>")
_PARA_CLOSE_RE = re.compile(r"(?i)</(p|div)\s*>")
_BREAK_RE = re.compile(r"(?i)<br\s*/?>|</?li\b[^>]*>")


def html_to_text(raw: str) -> str:
    """Turn the markup databases embed in titles and abstracts into plain text.

    Europe PMC returns structured abstracts as HTML — "<h4>Background</h4>Breast
    cancer is..." — and titles carry inline tags such as <sup>. Rendering that
    verbatim shows the tags to the reader, so headings become their own line and
    every other tag is dropped.
    """
    if not raw:
        return ""
    text = _BLOCK_OPEN_RE.sub("\n\n", raw)
    text = _BLOCK_CLOSE_RE.sub("\n", text)      # heading sits directly above its text
    text = _PARA_CLOSE_RE.sub("\n\n", text)
    text = _BREAK_RE.sub("\n", text)
    text = _TAG_RE.sub("", text)                # inline tags: <sup>, <i>, <italic>…
    text = unescape(text)                       # &amp;, &#x2019;, &lt; …
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalise_title(title: str) -> str:
    return " ".join(_WORD_RE.findall((title or "").lower()))
