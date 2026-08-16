"""MeSH descriptor validation against NCBI.

An LLM readily produces plausible-but-fake descriptors — "Cervical Neoplasms"
instead of "Uterine Cervical Neoplasms". A fake term matches zero articles, and
when it is the only term in an AND clause the whole query collapses to nothing.

Every proposed term is therefore checked against NCBI's MeSH database and either
kept, corrected to the official descriptor, or converted to a free-text search
so no clause is ever silently dead.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from medref.core.config import settings
from medref.core.logging import get_logger
from medref.core.http import make_client

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
log = get_logger("mesh")


@dataclass
class MeshValidation:
    valid: list[str] = field(default_factory=list)          # already official
    corrected: dict[str, str] = field(default_factory=dict)  # proposed -> official
    unmatched: list[str] = field(default_factory=list)       # no descriptor at all
    error: str = ""

    @property
    def final_terms(self) -> list[str]:
        """The term list to actually search with."""
        terms = list(self.valid)
        for official in self.corrected.values():
            if official not in terms:
                terms.append(official)
        return terms

    @property
    def changed(self) -> bool:
        return bool(self.corrected or self.unmatched)

    def summary(self) -> str:
        bits = []
        if self.corrected:
            bits.append(
                "corrected " + ", ".join(f"{old} → {new}" for old, new in self.corrected.items())
            )
        if self.unmatched:
            bits.append(
                "no MeSH descriptor for " + ", ".join(self.unmatched)
                + " (searched as free text instead)"
            )
        return "; ".join(bits)


class MeshValidator:
    """Checks terms against NCBI's MeSH database, respecting its rate limit."""

    def __init__(self) -> None:
        # NCBI allows 3 requests/second without a key, 10 with one.
        self._delay = 0.11 if settings.ncbi_api_key else 0.36

    def validate(self, terms: list[str]) -> MeshValidation:
        result = MeshValidation()
        terms = [t.strip() for t in terms if t.strip()]
        if not terms:
            return result

        try:
            with make_client() as client:
                for term in terms:
                    # 1. Already an official descriptor? Then never touch it.
                    #    Skipping this check is dangerous: a fuzzy MeSH lookup for
                    #    a valid term like "Health Education" happily returns a
                    #    different, much narrower descriptor.
                    if self._indexes_articles(client, term):
                        result.valid.append(term)
                        log.info("MeSH valid: %r", term)
                        time.sleep(self._delay)
                        continue

                    # 2. Not valid — ask NCBI which descriptor it maps to, and
                    #    only accept a genuinely related one.
                    official, synonyms = self._lookup(client, term)
                    if (
                        official
                        and official.lower() != term.lower()
                        and self._is_related(term, official, synonyms)
                        and self._indexes_articles(client, official)
                    ):
                        result.corrected[term] = official
                        log.info("MeSH corrected: %r -> %r", term, official)
                    else:
                        result.unmatched.append(term)
                        log.info(
                            "MeSH unmatched: %r (best candidate %r rejected as unrelated)",
                            term,
                            official,
                        )
                    time.sleep(self._delay)
        except Exception as exc:  # noqa: BLE001 - validation must never block a search
            result.error = f"MeSH validation unavailable: {exc}"
            for term in terms:
                if term not in result.valid and term not in result.corrected:
                    if term in result.unmatched:
                        result.unmatched.remove(term)
                    result.valid.append(term)   # assume good rather than discard
        return result

    def _indexes_articles(self, client, term: str) -> bool:
        """True if PubMed actually indexes articles under this exact descriptor.

        This is the ground truth for 'is it a real MeSH term': a fabricated
        descriptor returns zero.
        """
        params = {
            "db": "pubmed",
            "term": f'"{term}"[MeSH Terms]',
            "retmode": "json",
            "retmax": 0,
        }
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key
        res = client.get(f"{EUTILS}/esearch.fcgi", params=params)
        res.raise_for_status()
        payload = res.json().get("esearchresult", {})
        try:
            return int(payload.get("count", 0) or 0) > 0
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _is_related(term: str, official: str, synonyms: list[str]) -> bool:
        """Guard against NCBI's fuzzy search returning an unrelated descriptor.

        A vague fragment like "Practice" otherwise maps to something such as
        "Surgeons", which indexes plenty of articles and so passes every other
        check while being semantically wrong. A real correction is one where the
        proposed term is an entry term of the descriptor, or is contained in it
        ("Cervical Neoplasms" -> "Uterine Cervical Neoplasms").
        """
        lowered = term.strip().lower()
        if any(lowered == s.strip().lower() for s in synonyms):
            return True
        return lowered in official.strip().lower()

    def _lookup(self, client, term: str) -> tuple[str | None, list[str]]:
        """Return (official descriptor, entry terms) for `term`."""
        params = {"db": "mesh", "term": term, "retmode": "json", "retmax": 1}
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key
        res = client.get(f"{EUTILS}/esearch.fcgi", params=params)
        res.raise_for_status()
        ids = res.json().get("esearchresult", {}).get("idlist", []) or []
        if not ids:
            return None, []

        time.sleep(self._delay)
        params = {"db": "mesh", "id": ids[0], "retmode": "json"}
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key
        res = client.get(f"{EUTILS}/esummary.fcgi", params=params)
        res.raise_for_status()
        entry = (res.json().get("result", {}) or {}).get(ids[0], {}) or {}
        mesh_terms = entry.get("ds_meshterms") or []

        if not mesh_terms:
            return None, []
        # ds_meshterms[0] is the preferred descriptor; the rest are entry terms.
        # If the proposed term appears anywhere in the list it is a legitimate
        # synonym, but PubMed only indexes the preferred form.
        return str(mesh_terms[0]), [str(t) for t in mesh_terms]


def apply_to_query(query: str, validation: MeshValidation) -> str:
    """Rewrite a PubMed query so no MeSH clause is left dead.

    Corrected terms are swapped for their official descriptor; terms with no
    descriptor at all are demoted to a `[tiab]` free-text search rather than
    left as a clause that matches nothing.
    """
    if not query:
        return query
    for proposed, official in validation.corrected.items():
        for tag in ("[MeSH Terms]", "[Mesh]", "[mesh]", "[MeSH]"):
            query = query.replace(f'"{proposed}"{tag}', f'"{official}"[MeSH Terms]')
            query = query.replace(f"{proposed}{tag}", f'"{official}"[MeSH Terms]')
    for term in validation.unmatched:
        for tag in ("[MeSH Terms]", "[Mesh]", "[mesh]", "[MeSH]"):
            query = query.replace(f'"{term}"{tag}', f'"{term}"[tiab]')
            query = query.replace(f"{term}{tag}", f'"{term}"[tiab]')
    return query
