# MedRef — project memory

Read this first in a new session. It records what the project is, and the
findings that were expensive to discover and easy to undo by accident.

## What this is

A PyQt6 desktop app for **Melek**, a doctor writing a medical thesis
(cervical cancer knowledge/attitudes/practices, Monastir, Tunisia). It turns a
thesis title into a proper search strategy, searches several literature
databases, de-duplicates, and downloads every legally free PDF.

Part 2 ("I want to discuss references") is planned but **not built** — the
welcome screen shows it disabled.

## Running it

```powershell
.\.venv\Scripts\python.exe run.py     # or F5 in VS Code, or -m medref
.\.venv\Scripts\python.exe smoke_test.py    # headless pipeline check
```

Python **3.11** venv. Never run `medref/main.py` directly — Python puts
`medref/` on the path instead of the project root and imports fail. `run.py`
exists to fix that. `PROJECT_ROOT` is `parents[2]` from `medref/core/config.py`;
if that file moves, `.env` and `data/` silently point at the wrong place.

## Layout

Layered; `struct_test` asserts the boundaries hold.

```
medref/
  core/     config (.env <- data/settings.json), logging, shared HTTP client
  domain/   Article, DownloadState, text helpers   <- no Qt, no I/O
  storage/  SQLite library (articles + searches + starred)
  search/   keywords (LLM), mesh validation, sources/{pubmed,europepmc,openalex,core,semanticscholar}
  access/   OA resolver (PMC -> Unpaywall -> CORE), downloader
  runtime/  QRunnable tasks + one controller per concern
  ui/       theme, main_window, welcome/, workspace/, dialogs/
```

Adding a database = one `SourceClient` subclass + one line in
`search/sources/__init__.py`.

## Hard-won findings — do not undo these

1. **MeSH validation order matters.** LLMs invent descriptors (`Cervical
   Neoplasms` → 0 hits). Always check "is this already valid in PubMed?" FIRST.
   A fuzzy MeSH lookup for the perfectly valid `Health Education` returns the
   unrelated `Education, Public Health Professional`. Corrections are also
   rejected unless the term is an entry term of, or contained in, the target
   (`Practice` → `Surgeons` was a real bad mapping caught this way).
2. **Europe PMC: never use `MESH:`.** Its MeSH index is sparse, and a `MESH:`
   term inside a parenthesised OR makes its parser silently drop the
   surrounding ANDs and return a constant 573,292. Use quoted-phrase boolean.
3. **Terms are separated by `;` not `,`** everywhere (UI fields and LLM
   prompts). MeSH descriptors contain commas: `Respiration, Artificial`.
   Comma-splitting shredded them into fakes and produced 8 hits instead of 732.
4. **Build queries in code, never ask the LLM for a query string.** PubMed
   syntax is full of double quotes and broke JSON parsing. The model returns
   concepts (`{name, mesh[], text[]}`); `build_pubmed_query` /
   `build_europepmc_query` assemble the syntax.
5. **Downloads are strictly sequential.** Parallel downloads make repositories
   return throttle pages that look exactly like "not a PDF". There is no
   concurrency setting; don't add one back.
6. **Validate PDFs by `%PDF` magic bytes.** Many "PDF" links return an HTML
   paywall page with HTTP 200.
7. **Conference abstract books pollute results.** Europe PMC indexes whole
   poster collections as one record (title literally `E-Posters`, no authors,
   matches almost any query). Filtered by publication type + the
   no-authors-and-no-abstract heuristic. `English Abstract` is a *legitimate*
   PubMed type for translated foreign-language papers — match types exactly,
   never by substring, or French-language Tunisian research disappears.
8. **`CONTACT_EMAIL` is not an API key.** It's an identification header that
   enables Unpaywall (which rejects placeholder addresses) and gets politer
   NCBI limits. Single biggest boost to PDF hit-rate.

## Sources — evidence, not opinion

| Source | Status |
|---|---|
| PubMed | Core. MeSH + `[tiab]` boolean. |
| Europe PMC | Core. Quoted-phrase boolean only. |
| OpenAlex | Added. ~10% records the others lack, and supplied a PDF link for **18/20** articles Europe PMC had none for. No key. |
| CORE | Added but **unverified** — needs a free key; drops unauthenticated requests without answering. Logs its real field names on first successful call so the parser can be tightened. Also used as the last step of the OA resolver. |
| Semantic Scholar | Off by default; unauthenticated endpoint is heavily throttled. No query language. |
| Springer | **Rejected** — all sampled Springer/BMC medical articles were already in Europe PMC. Pure duplication, and needs a key. |
| ClinicalTrials.gov | **Not added** — its PDFs are trial protocols, not papers. Useful only because 15/25 studies cite articles by PMID. |
| WHO Global Index Medicus / African Index Medicus / SciELO | **Most relevant for Tunisia but unusable** — no public API (connection refused / Cloudflare 403). |

## Features built

Welcome screen (typed greeting, two cards) · light mint theme
(`ui/theme.py`) · editable strategy fields that rebuild queries instantly in
code (no LLM, no button) · per-source query syntax · year filter translated per
database · auto-fetch all pages with a 500-record cap and Stop · junk-record
filter · resizable/reorderable columns · settings dialog (`data/settings.json`
overrides `.env`) · rotating log at `data/logs/medref.log` (LLM replies and MeSH
decisions go here, not the UI) · **★ starring + a dedicated "My library" page**
(`ui/library/page.py`, stack index 2, its own header/actions/detail pane),
persisted in SQLite and re-marked on later searches.

**Tables start unsorted on purpose.** `setSortingEnabled(True)` makes Qt sort by
column 0, which is now the star — so starring an article made it jump to the top.
`proxy.sort(-1)` keeps results in the order the sources returned them; header
clicks still sort.

## Watch out

- **PDF folder is currently the project root** — 100+ PDFs sit beside the code.
  `.gitignore` covers `*.pdf`/`*.part`, but it should be moved to `data/pdfs`
  via Settings → Downloads.
- **Test the button, not just the function.** A rename left
  `plan.general_query` in `_start_search` and crashed on every Search click
  because no test ever clicked it. `flow_test` now drives the real path, and a
  static guard checks every `plan.<attr>` against `KeywordPlan`.
- Capture screenshots of **the app window only** (PrintWindow on its HWND),
  never the full screen.
- The OpenRouter key in `.env` has been exposed in chat; rotate it when
  convenient.

## Next steps discussed

CORE verification once a key exists · part 2 (discuss references) · possibly
mining ClinicalTrials.gov records for cited PMIDs.
