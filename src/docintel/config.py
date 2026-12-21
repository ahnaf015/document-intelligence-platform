"""Runtime configuration, loaded from the environment / a local ``.env``.

Everything that varies between a laptop, CI, and the cloud lives here — API keys, default model
names, and on-disk locations for the cache and the DuckDB file. Nothing here requires a key to
*import*: the mock provider and the whole test suite run with an empty environment.

Keys are read lazily by the providers, never logged, and never written to the journal or the DB.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root = three parents up from this file (src/docintel/config.py -> repo/).
_REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Process configuration. Field names map to ``DOCINTEL_*`` env vars (plus the raw key names)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="DOCINTEL_",
        extra="ignore",
        populate_by_name=True,  # allow Settings(openai_api_key=...) as well as the OPENAI_API_KEY alias
    )

    # --- provider credentials (read from the *unprefixed* standard names) ---
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    anthropic_api_key: str | None = Field(default=None, alias="ANTHROPIC_API_KEY")

    # --- default models (overridable per run on the CLI) ---
    openai_model: str = "gpt-4o-mini"
    anthropic_model: str = "claude-haiku-5-5"

    # --- generation params (kept fixed across a run; part of the cache key) ---
    temperature: float = 0.0
    max_output_tokens: int = 4096

    # --- observability ---
    phoenix_endpoint: str | None = Field(default=None, alias="PHOENIX_COLLECTOR_ENDPOINT")
    tracing_enabled: bool = False

    # --- on-disk locations (under the repo, all gitignored) ---
    data_dir: Path = _REPO_ROOT / "data"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "docintel.duckdb"

    def require_openai_key(self) -> str:
        if not self.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not set. Add it to .env to run the OpenAI provider.")
        return self.openai_api_key

    def require_anthropic_key(self) -> str:
        if not self.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Add it to .env to run the Anthropic provider.")
        return self.anthropic_api_key


def load_settings() -> Settings:
    """Load settings from the environment and ``.env`` (cheap; call where needed)."""
    return Settings()
