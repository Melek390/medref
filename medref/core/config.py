"""Application settings.

Three layers, later ones winning: dataclass defaults -> `.env` -> the user
settings file written by the in-app Settings dialog (`data/settings.json`).
`.env` stays the place for secrets you would rather not have an app rewrite.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# medref/core/config.py -> medref/core -> medref -> the project root.
# parents[2] rather than a chain of .parent, so the depth is stated once and
# a future move of this file fails loudly instead of silently pointing at the
# wrong directory for .env and data/.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

APP_NAME = "MedRef"
USER_AGENT = f"{APP_NAME}/0.1 (medical literature search; contact: {os.getenv('CONTACT_EMAIL', 'unset')})"


def _env(*names: str, default: str = "") -> str:
    """First non-empty value among several accepted env var spellings."""
    for name in names:
        value = os.getenv(name)
        if value:
            return value.strip()
    return default


@dataclass
class Settings:
    # --- LLM (OpenRouter) ---
    openrouter_api_key: str = field(
        default_factory=lambda: _env("OPEN_ROUTER_API_KEY", "OPENROUTER_API_KEY")
    )
    llm_model: str = field(
        default_factory=lambda: _env("LLM_MODEL", default="anthropic/claude-haiku-4.5")
    )
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # --- Source API keys (all optional; sources degrade gracefully) ---
    ncbi_api_key: str = field(default_factory=lambda: _env("NCBI_API_KEY"))
    semantic_scholar_api_key: str = field(default_factory=lambda: _env("SEMANTIC_SCHOLAR_API_KEY"))
    core_api_key: str = field(default_factory=lambda: _env("CORE_API_KEY"))

    # --- Unpaywall requires a contact email; without it we skip that resolver ---
    contact_email: str = field(default_factory=lambda: _env("CONTACT_EMAIL", "UNPAYWALL_EMAIL"))

    # --- Institutional proxy prefix, e.g. https://login.ezproxy.univ.xx/login?url= ---
    proxy_prefix: str = field(default_factory=lambda: _env("PROXY_PREFIX"))

    # --- Who the greeting addresses ---
    user_name: str = field(default_factory=lambda: _env("USER_NAME", default="Melek"))

    # --- Local storage ---
    data_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "data")
    # Empty means "use data_dir/pdfs"; the Settings dialog writes an absolute path here.
    pdf_dir_override: str = field(default_factory=lambda: _env("PDF_DIR"))
    page_size: int = 25
    # Ceiling for "fetch everything" mode, so a broad query can't spin forever.
    max_auto_results: int = field(
        default_factory=lambda: int(_env("MAX_AUTO_RESULTS", default="500"))
    )
    http_timeout: float = 30.0
    # Downloads are strictly sequential — see DownloadController. Concurrency
    # made repositories serve throttle pages that looked like missing PDFs.

    def __post_init__(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.load_user_settings()
        self.ensure_dirs()

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        try:
            self.pdf_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            # A bad saved path must not stop the app booting — fall back.
            self.pdf_dir_override = ""
            self.pdf_dir.mkdir(parents=True, exist_ok=True)

    @property
    def pdf_dir(self) -> Path:
        return Path(self.pdf_dir_override) if self.pdf_dir_override else self.data_dir / "pdfs"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "library.db"

    @property
    def settings_file(self) -> Path:
        return self.data_dir / "settings.json"

    @property
    def has_llm(self) -> bool:
        return bool(self.openrouter_api_key)

    # ---------- persistence for the Settings dialog ----------

    #: Fields the dialog may write. Anything not listed stays .env-only.
    PERSISTED = (
        "pdf_dir_override",
        "proxy_prefix",
        "user_name",
        "contact_email",
        "max_auto_results",
        "page_size",
        "openrouter_api_key",
        "llm_model",
        "ncbi_api_key",
        "semantic_scholar_api_key",
        "core_api_key",
    )

    def load_user_settings(self) -> None:
        try:
            stored = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for name in self.PERSISTED:
            if name in stored and stored[name] not in (None, ""):
                current = getattr(self, name)
                value = stored[name]
                setattr(self, name, type(current)(value) if isinstance(current, int) else value)

    def save_user_settings(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = {name: getattr(self, name) for name in self.PERSISTED}
        self.settings_file.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )


settings = Settings()
