"""Single source of truth for runtime settings and shared configuration.

* Secrets and machine-specific values come from environment variables
  (optionally loaded from a local, git-ignored `.env` file).
* Taxonomy, priority matrix and thresholds come from `resolveiq/config/*.json`.

Usage:
    from resolveiq.core.settings import get_settings
    settings = get_settings()
    settings.thresholds.retrieval.top_k_retrieve
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator

from resolveiq.core.errors import ConfigError

PACKAGE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = PACKAGE_DIR.parent
CONFIG_DIR = PACKAGE_DIR / "config"

DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"  # verified available on 2026-12-10 (llama-3.3-70b-versatile was retired)
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384

PRIORITY_LEVELS = ("High", "Medium", "Low")
PRIORITIES = ("P1", "P2", "P3", "P4")


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- taxonomy
class Subcategory(_Config):
    name: str
    definition: str


class Category(_Config):
    name: str
    assignment_group: str
    subcategories: list[Subcategory] = Field(min_length=1)


class Taxonomy(_Config):
    version: str
    description: str = ""
    categories: list[Category] = Field(min_length=1)
    services: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_names(self) -> "Taxonomy":
        names = [c.name for c in self.categories]
        if len(names) != len(set(names)):
            raise ValueError("duplicate category names in taxonomy")
        for c in self.categories:
            subs = [s.name for s in c.subcategories]
            if len(subs) != len(set(subs)):
                raise ValueError(f"duplicate subcategory names in category {c.name!r}")
        return self

    def category_names(self) -> list[str]:
        return [c.name for c in self.categories]

    def get_category(self, name: str) -> Category | None:
        return next((c for c in self.categories if c.name == name), None)

    def subcategory_names(self, category: str) -> list[str]:
        cat = self.get_category(category)
        return [s.name for s in cat.subcategories] if cat else []

    def is_valid(self, category: str, subcategory: str | None = None) -> bool:
        cat = self.get_category(category)
        if cat is None:
            return False
        return subcategory is None or subcategory in self.subcategory_names(category)

    def assignment_group(self, category: str) -> str | None:
        cat = self.get_category(category)
        return cat.assignment_group if cat else None


# --------------------------------------------------------------------------- priority
class PriorityOverride(_Config):
    id: str
    description: str
    when: dict[str, str]
    minimum_priority: str


class PriorityMatrixConfig(_Config):
    version: str
    description: str = ""
    levels: list[str]
    impact_definitions: dict[str, str]
    urgency_definitions: dict[str, str]
    priority_labels: dict[str, str]
    matrix: dict[str, dict[str, str]]
    overrides: list[PriorityOverride] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _complete(self) -> "PriorityMatrixConfig":
        levels = set(PRIORITY_LEVELS)
        if set(self.levels) != levels:
            raise ValueError(f"levels must be exactly {PRIORITY_LEVELS}")
        if set(self.impact_definitions) != levels or set(self.urgency_definitions) != levels:
            raise ValueError("impact/urgency definitions must cover all levels")
        if set(self.priority_labels) != set(PRIORITIES):
            raise ValueError(f"priority_labels must cover {PRIORITIES}")
        if set(self.matrix) != levels:
            raise ValueError("matrix must have one row per impact level")
        for impact, row in self.matrix.items():
            if set(row) != levels:
                raise ValueError(f"matrix row {impact!r} must cover all urgency levels")
            if not set(row.values()) <= set(PRIORITIES):
                raise ValueError(f"matrix row {impact!r} contains an unknown priority")
        for o in self.overrides:
            if o.minimum_priority not in PRIORITIES:
                raise ValueError(f"override {o.id} has unknown minimum_priority")
        return self


# --------------------------------------------------------------------------- thresholds
class RetrievalThresholds(_Config):
    top_k_retrieve: int = Field(ge=1, le=100)
    top_k_display: int = Field(ge=1, le=50)
    max_evidence_for_llm: int = Field(ge=1, le=20)
    evidence_floor: float = Field(ge=-1, le=1)
    duplicate_threshold: float = Field(ge=-1, le=1)
    duplicate_window_hours: float = Field(gt=0)


class EvidenceThresholds(_Config):
    strong_min_top_similarity: float = Field(ge=-1, le=1)
    strong_min_matches: int = Field(ge=1)
    agreement_ratio_min: float = Field(ge=0, le=1)
    recurrence_min_matches: int = Field(ge=1)


class ClassificationThresholds(_Config):
    vote_share_high: float = Field(ge=0, le=1)


class InputThresholds(_Config):
    min_description_words: int = Field(ge=1)


class Thresholds(_Config):
    version: str
    calibrated: bool
    warning: str = ""
    retrieval: RetrievalThresholds
    evidence: EvidenceThresholds
    classification: ClassificationThresholds
    input: InputThresholds


# --------------------------------------------------------------------------- settings
class Settings(_Config):
    # Credentials (environment only; never hardcoded, never logged)
    groq_api_key: SecretStr | None = None
    analyst_api_key: SecretStr | None = None
    security_analyst_api_key: SecretStr | None = None

    # Models
    groq_model: str = DEFAULT_GROQ_MODEL
    groq_timeout_seconds: float = 30.0
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    embedding_dimension: int = EMBEDDING_DIMENSION

    # Storage
    db_path: Path
    vector_index_path: Path
    chroma_collection: str = "resolveiq_tickets"
    dataset_dir: Path

    # UI -> API
    api_base_url: str = "http://localhost:8000"

    # Shared configuration files
    taxonomy: Taxonomy
    priority_matrix: PriorityMatrixConfig
    thresholds: Thresholds


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # python-dotenv is optional
        return
    load_dotenv(PROJECT_ROOT / ".env", override=False)


def _read_json(name: str) -> Any:
    path = CONFIG_DIR / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"missing config file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path}: {exc}") from exc


def _path_from_env(var: str, default: str) -> Path:
    path = Path(os.getenv(var, default))
    return path if path.is_absolute() else PROJECT_ROOT / path


def _secret(var: str) -> SecretStr | None:
    value = os.getenv(var, "").strip()
    return SecretStr(value) if value else None


def load_settings() -> Settings:
    """Build Settings from the environment and config files (no caching)."""
    _load_dotenv()
    try:
        return Settings(
            groq_api_key=_secret("GROQ_API_KEY"),
            analyst_api_key=_secret("RESOLVEIQ_ANALYST_KEY"),
            security_analyst_api_key=_secret("RESOLVEIQ_SECURITY_ANALYST_KEY"),
            groq_model=os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL),
            groq_timeout_seconds=float(os.getenv("GROQ_TIMEOUT_SECONDS", "30")),
            embedding_model=os.getenv("RESOLVEIQ_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
            db_path=_path_from_env("RESOLVEIQ_DB_PATH", "storage/resolveiq.db"),
            vector_index_path=_path_from_env("RESOLVEIQ_VECTOR_INDEX_PATH", "storage/chroma"),
            chroma_collection=os.getenv("RESOLVEIQ_CHROMA_COLLECTION", "resolveiq_tickets"),
            dataset_dir=_path_from_env("RESOLVEIQ_DATASET_DIR", "datasets"),
            api_base_url=os.getenv("RESOLVEIQ_API_URL", "http://localhost:8000"),
            taxonomy=Taxonomy.model_validate(_read_json("taxonomy.json")),
            priority_matrix=PriorityMatrixConfig.model_validate(_read_json("priority_matrix.json")),
            thresholds=Thresholds.model_validate(_read_json("thresholds.json")),
        )
    except (ValidationError, ValueError) as exc:
        raise ConfigError(f"invalid configuration: {exc}") from exc


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings. Tests can call `get_settings.cache_clear()` after changing env vars."""
    return load_settings()
