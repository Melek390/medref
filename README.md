# MedRef

Find the references for your medical thesis — and get the PDFs.

Give it a thesis title. It asks an LLM to build a proper search strategy
(validated MeSH terms plus a boolean query), searches five literature databases
in parallel, de-duplicates the results, and downloads every PDF that is legally
free. Star the ones you want and they go to your personal library.

Built with PyQt6 for a doctor writing a thesis, not for a terminal.

## Features

- **Search strategy from a title** — concepts, MeSH descriptors and a boolean
  query, each database getting the syntax it actually understands.
- **MeSH validation against NCBI** — LLMs invent plausible descriptors that
  match zero articles; every one is checked, corrected or demoted to free text.
- **Five sources** — PubMed, Europe PMC, OpenAlex, CORE, Semantic Scholar.
- **PDFs, verified** — open-access cascade (PMC → Unpaywall → CORE), with every
  download checked for a real `%PDF` header rather than a paywall page.
- **Paywalled articles** — one-click institutional proxy, a pre-written request
  to the author, and a CSV of what is missing for interlibrary loan.
- **Filters** — publication year, and an option to drop conference abstract
  books and editorials, which otherwise flood results.
- **My library** — star articles, export the set as RIS for Zotero or EndNote.

## Install and run

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Start it with `run.py` (or `python -m medref`), **not** `medref/main.py` — the
latter puts the wrong directory on the import path.

`smoke_test.py` exercises the search and download pipeline without a GUI.

## Configuration

Copy the keys you have into a `.env` file next to `run.py`. Everything is
optional — the app runs without any of it, just with fewer features.

| Variable | What it unlocks |
|---|---|
| `OPEN_ROUTER_API_KEY` | LLM search-strategy generation (default model: Claude Haiku 4.5) |
| `CONTACT_EMAIL` | The Unpaywall resolver — the single biggest boost to PDF hit-rate. Not a key; free APIs ask callers to identify themselves. |
| `NCBI_API_KEY` | Raises PubMed from 3 to 10 requests/second |
| `CORE_API_KEY` | The CORE source and repository copies of paywalled papers |
| `SEMANTIC_SCHOLAR_API_KEY` | Semantic Scholar (throttled without one) |
| `PROXY_PREFIX` | Your library's EZproxy prefix for one-click institutional access |

Most of these are also editable in **⚙ Settings**, which writes
`data/settings.json` and takes precedence over `.env`.

## Layout

Layered — each package depends only on the ones above it, and `domain` holds no
Qt, no network and no database.

```
medref/
  core/     config, logging, shared HTTP client
  domain/   Article record and text helpers
  storage/  SQLite library
  search/   strategy, MeSH validation, one client per database
  access/   open-access resolver and PDF downloader
  runtime/  background tasks and controllers
  ui/       welcome screen, search workspace, library page, dialogs
```

Adding a database means one `SourceClient` subclass and one line in
`medref/search/sources/__init__.py`.

Downloads, logs and the library live in `data/`, which is git-ignored.

## Status

The search half is complete. "Discuss references" — asking questions about the
papers you have collected — is planned and shown as *Coming soon*.
