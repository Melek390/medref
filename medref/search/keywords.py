"""Turns a thesis title / research topic into search strategies, via an LLM.

Uses OpenRouter (OpenAI-compatible endpoint). If no key is configured or the
call fails, we fall back to a naive query built from the topic itself so the
application stays usable.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import httpx

from medref.core.config import USER_AGENT, settings
from medref.core.logging import get_logger
from medref.search.mesh import MeshValidator, apply_to_query

log = get_logger("keywords")

SYSTEM_PROMPT = """You are a medical librarian who builds literature search strategies for \
doctors writing theses and systematic reviews.

Given a research topic, break it into its core CONCEPTS. Reply with JSON only, in this shape:
{
  "concepts": [
    {
      "name": "short label for this concept",
      "mesh": ["Official MeSH Descriptor"],
      "text": ["free text synonym", "abbreviation"]
    }
  ],
  "notes": "..."
}

Write plain terms only. Never write quotation marks, brackets, field tags such as [MeSH Terms]
or [tiab], or the words AND / OR anywhere in your reply. The application assembles every
database's query itself from your terms.

Rules for concepts: give 2-4 concepts — the ones a paper MUST cover to be relevant. Every extra
concept excludes more, so leave out study designs, countries and method words unless the topic
is meaningless without them. Each concept needs at least one "text" entry, so a wrong MeSH
descriptor can never empty the query.

Rules for mesh: official MeSH descriptors only, in their exact form (Uterine Cervical Neoplasms,
not Cervical Neoplasms; Respiration, Artificial, not Mechanical Ventilation). If unsure of the
official form, put the term in "text" instead. An empty mesh list is fine.

Rules for text: give 2-5 natural phrases per concept — the wording authors actually use in a
title or abstract, including common abbreviations. These are searched as exact phrases on
databases other than PubMed, so prefer real phrases ("cervical cancer screening") over single
generic words."""


MAX_CONCEPTS = 4


@dataclass
class Concept:
    """One idea a relevant paper must cover, with its MeSH and free-text forms."""

    name: str = ""
    mesh: list[str] = field(default_factory=list)
    text: list[str] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.mesh and not self.text

    @property
    def plain_terms(self) -> list[str]:
        """Free-text terms for engines with no query language at all."""
        return list(dict.fromkeys(self.text + self.mesh))

    def clause(self) -> str:
        parts = [f'"{term}"[MeSH Terms]' for term in self.mesh]
        parts += [f'"{term}"[tiab]' for term in self.text]
        return "(" + " OR ".join(parts) + ")" if parts else ""


def parse_concepts(raw: object) -> list[Concept]:
    """Read the concept list out of an LLM reply, tolerating sloppy shapes."""
    concepts: list[Concept] = []
    if not isinstance(raw, list):
        return concepts
    for item in raw:
        if not isinstance(item, dict):
            continue
        concept = Concept(
            name=str(item.get("name", "") or "").strip(),
            mesh=[str(t).strip() for t in (item.get("mesh") or []) if str(t).strip()],
            text=[str(t).strip() for t in (item.get("text") or []) if str(t).strip()],
        )
        if not concept.is_empty:
            concepts.append(concept)
    return concepts


def _reconcile_terms(
    concepts: list[Concept], mesh_terms: list[str], keywords: list[str]
) -> list[Concept]:
    """Force the concepts to use exactly the terms the user supplied.

    A model may split a comma-containing descriptor ("Health Knowledge,
    Attitudes, Practice" -> two fragments) or quietly drop one. Fragments are
    discarded and any missing term is restored, always by widening an existing
    OR group — never by adding an AND group, which could only narrow the search.
    """
    if not concepts:
        return concepts

    wanted_mesh = {t.lower(): t for t in mesh_terms}
    wanted_text = {t.lower(): t for t in keywords}
    orphaned: dict[int, list[str]] = {}

    for index, concept in enumerate(concepts):
        kept_mesh, kept_text, dropped = [], [], []
        for term in concept.mesh:
            (kept_mesh if term.lower() in wanted_mesh else dropped).append(term)
        for term in concept.text:
            (kept_text if term.lower() in wanted_text else dropped).append(term)
        concept.mesh = [wanted_mesh[t.lower()] for t in kept_mesh]
        concept.text = [wanted_text[t.lower()] for t in kept_text]
        if dropped:
            orphaned[index] = dropped

    used = {t.lower() for c in concepts for t in (*c.mesh, *c.text)}

    def home_for(term: str) -> int:
        # Prefer the concept whose discarded fragments came from this term.
        for index, fragments in orphaned.items():
            if any(f.lower() in term.lower() for f in fragments):
                return index
        return 0

    for lowered, original in wanted_mesh.items():
        if lowered not in used:
            concepts[home_for(original)].mesh.append(original)
    for lowered, original in wanted_text.items():
        if lowered not in used:
            concepts[home_for(original)].text.append(original)

    return [c for c in concepts if not c.is_empty]


def rebuild_from_terms(
    plan: "KeywordPlan", mesh_terms: list[str], keywords: list[str]
) -> "KeywordPlan":
    """Regenerate both queries from hand-edited term lists.

    Done locally and instantly — no LLM call. The existing concept grouping is
    reused so synonyms stay together; terms the user added land in the concept
    they most plausibly belong to, and removed terms simply disappear.
    """
    plan.mesh_terms = [t.strip() for t in mesh_terms if t.strip()]
    plan.keywords = [t.strip() for t in keywords if t.strip()]

    concepts = plan.concepts or [Concept(name="topic")]
    plan.concepts = _reconcile_terms(concepts, plan.mesh_terms, plan.keywords)
    plan.pubmed_query = build_pubmed_query(plan.concepts)
    plan.europepmc_query = build_europepmc_query(plan.concepts)
    return plan


def build_europepmc_query(concepts: list[Concept]) -> str:
    """Assemble a Europe PMC boolean query.

    Free text only, deliberately. Europe PMC's MESH: field is sparsely
    populated (a fraction of PubMed's indexing) and — worse — putting MESH:
    inside a parenthesised OR group makes its parser drop the surrounding AND
    clauses and return a constant hit count. Quoted phrases joined with
    OR/AND behave correctly, so that is what we use.
    """
    groups = []
    for concept in concepts[:MAX_CONCEPTS]:
        # MeSH descriptors are perfectly good phrases even where MESH: is not.
        phrases = list(dict.fromkeys(concept.text + concept.mesh))
        if phrases:
            groups.append("(" + " OR ".join(f'"{p}"' for p in phrases) + ")")
    return " AND ".join(groups)


def build_pubmed_query(concepts: list[Concept]) -> str:
    """Assemble the boolean query in code.

    Doing this here rather than asking the LLM for a query string avoids the
    JSON-escaping failure that a quote-laden query inevitably causes, and lets
    us enforce the concept ceiling instead of merely requesting it.
    """
    clauses = [c.clause() for c in concepts[:MAX_CONCEPTS]]
    return " AND ".join(c for c in clauses if c)


@dataclass
class KeywordPlan:
    mesh_terms: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    concepts: list[Concept] = field(default_factory=list)
    pubmed_query: str = ""      # MeSH + [tiab], PubMed syntax
    europepmc_query: str = ""   # quoted-phrase boolean, Europe PMC syntax
    notes: str = ""
    generated_by_llm: bool = False
    mesh_note: str = ""      # detail for the log, not the UI
    mesh_changes: int = 0    # how many descriptors were corrected or demoted
    error: str = ""


def _fallback(topic: str, error: str = "") -> KeywordPlan:
    cleaned = re.sub(r"[^\w\s-]", " ", topic).strip()
    words = [w for w in cleaned.split() if len(w) > 3][:8]
    return KeywordPlan(
        keywords=words,
        pubmed_query=cleaned,
        europepmc_query=cleaned,
        notes="Fallback strategy: the topic used as-is (no LLM keyword expansion).",
        generated_by_llm=False,
        error=error,
    )


def _repair_inner_quotes(text: str) -> str:
    """Escape stray double quotes inside JSON string values.

    Belt and braces: the prompt now forbids quotes in the reply, but a model
    that slips one in should degrade to a warning, not a failed strategy.
    """
    out: list[str] = []
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if escaped:
            out.append(char)
            escaped = False
            continue
        if char == "\\":
            out.append(char)
            escaped = True
            continue
        if char == '"':
            if not in_string:
                in_string = True
                out.append(char)
                continue
            # Closing quote only if the next non-space char can follow a string.
            following = text[index + 1:index + 12].lstrip()
            if following[:1] in {",", "}", "]", ":", ""}:
                in_string = False
                out.append(char)
            else:
                out.append('\\"')     # a quote inside the value
            continue
        out.append(char)
    return "".join(out)


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    candidates = [text] + ([match.group(0)] if match else [])
    candidates += [_repair_inner_quotes(c) for c in list(candidates)]
    last_error: Exception | None = None
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_error = exc
    raise last_error if last_error else json.JSONDecodeError("no JSON found", text, 0)


class KeywordService:
    """Single LLM call: topic -> search strategy."""

    def generate(self, topic: str) -> KeywordPlan:
        topic = (topic or "").strip()
        if not topic:
            return KeywordPlan(error="No topic given.")
        if not settings.has_llm:
            return _fallback(topic, "No OpenRouter API key configured (set OPEN_ROUTER_API_KEY in .env).")

        body = {
            "model": settings.llm_model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Research topic: {topic}"},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": 1200,
        }
        headers = {
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "X-Title": "MedRef",
        }

        try:
            with httpx.Client(timeout=settings.http_timeout) as client:
                res = client.post(
                    f"{settings.openrouter_base_url}/chat/completions",
                    json=body,
                    headers=headers,
                )
                if res.status_code >= 400:
                    detail = self._error_detail(res)
                    return _fallback(topic, f"LLM call failed ({res.status_code}): {detail}")
                payload = res.json()
                content = payload["choices"][0]["message"]["content"]
                log.info("generate(%r) raw reply:\n%s", topic[:80], content)
                data = _extract_json(content)
        except Exception as exc:  # noqa: BLE001
            log.exception("generate failed")
            return _fallback(topic, f"LLM call failed: {exc}")

        concepts = parse_concepts(data.get("concepts"))
        plan = KeywordPlan(
            concepts=concepts,
            mesh_terms=[t for c in concepts for t in c.mesh]
            or [str(t) for t in data.get("mesh_terms", []) if t],
            keywords=[t for c in concepts for t in c.text]
            or [str(t) for t in data.get("keywords", []) if t],
            # Built here from the concepts; the string form is only a fallback
            # for a reply that ignored the schema.
            pubmed_query=build_pubmed_query(concepts)
            or str(data.get("pubmed_query", "") or "").strip(),
            europepmc_query=build_europepmc_query(concepts),
            notes=str(data.get("notes", "") or "").strip(),
            generated_by_llm=True,
        )
        if not plan.pubmed_query and not plan.europepmc_query:
            return _fallback(topic, "LLM returned an empty strategy.")
        return self._validate_mesh(plan)

    @staticmethod
    def _validate_mesh(plan: KeywordPlan) -> KeywordPlan:
        """Check every MeSH descriptor against NCBI and repair the query."""
        if not plan.mesh_terms:
            return plan
        validation = MeshValidator().validate(plan.mesh_terms)
        if validation.error:
            plan.mesh_note = validation.error
            return plan

        if validation.changed:
            if plan.concepts:
                # Structural repair: swap corrected descriptors in place and move
                # unmatched ones into the concept's free-text list, so they still
                # search instead of leaving a clause that matches nothing.
                for concept in plan.concepts:
                    repaired: list[str] = []
                    for term in concept.mesh:
                        if term in validation.corrected:
                            repaired.append(validation.corrected[term])
                        elif term in validation.unmatched:
                            if term not in concept.text:
                                concept.text.append(term)
                        else:
                            repaired.append(term)
                    concept.mesh = repaired
                plan.pubmed_query = build_pubmed_query(plan.concepts)
                plan.mesh_terms = [t for c in plan.concepts for t in c.mesh]
                plan.keywords = [t for c in plan.concepts for t in c.text]
            else:
                plan.pubmed_query = apply_to_query(plan.pubmed_query, validation)
                plan.mesh_terms = validation.final_terms
            plan.mesh_note = "MeSH check — " + validation.summary()
            plan.mesh_note = validation.summary()
            plan.mesh_changes = len(validation.corrected) + len(validation.unmatched)
        else:
            plan.mesh_note = f"all {len(plan.mesh_terms)} descriptors valid"
        log.info(
            "MeSH validation: %d valid, %d corrected, %d unmatched | %s",
            len(validation.valid),
            len(validation.corrected),
            len(validation.unmatched),
            validation.summary() or "no changes",
        )
        log.info("final PubMed query: %s", plan.pubmed_query)
        log.info("final Europe PMC query: %s", plan.europepmc_query)
        return plan

    @staticmethod
    def _error_detail(res: httpx.Response) -> str:
        try:
            return str(res.json().get("error", {}).get("message", res.text))[:300]
        except Exception:  # noqa: BLE001
            return res.text[:300]
