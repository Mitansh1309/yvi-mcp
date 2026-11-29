"""Settings and packaged configuration loaders (docs/contracts.md B3).

``Settings`` reads every ``YVI_*`` environment variable (and a git-ignored ``.env``).
``load_quota_config`` and ``load_weights`` read the TOML files shipped in ``yvi_mcp/data``.
"""

# Owner: MS, Day 1

import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Literal

import platformdirs
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

QuotaModel = Literal["buckets", "units"]


@dataclass(frozen=True)
class QuotaConfig:
    """Contents of ``data/quota.toml``, with any model override applied."""

    model: QuotaModel
    reserve_percent: int
    timezone: str
    limits: dict[str, int] = field(default_factory=dict)  # bucket -> daily limit
    costs: dict[str, int] = field(default_factory=dict)  # api_method -> units per call

    @property
    def buckets(self) -> list[str]:
        """Buckets that are tracked in this model."""
        return ["units", "search"] if self.model == "buckets" else ["units"]


def _read_packaged_toml(name: str) -> dict:
    text = resources.files("yvi_mcp").joinpath("data", name).read_text(encoding="utf-8")
    return tomllib.loads(text)


def load_quota_config(model: QuotaModel | None = None) -> QuotaConfig:
    """Load ``quota.toml``. ``model`` overrides the file's ``model`` (``YVI_QUOTA_MODEL``)."""
    raw = _read_packaged_toml("quota.toml")
    chosen = model or raw["model"]
    if chosen not in ("buckets", "units"):
        raise ValueError(f"quota model must be 'buckets' or 'units', got {chosen!r}")
    limits = {k: int(v) for k, v in raw["limits"].items()}
    if chosen == "units":
        limits = {"units": limits["units"]}
    return QuotaConfig(
        model=chosen,
        reserve_percent=int(raw["reserve_percent"]),
        timezone=str(raw["timezone"]),
        limits=limits,
        costs={k: int(v) for k, v in raw["costs"].items()},
    )


def load_weights() -> dict:
    """Load ``weights.toml`` as a nested dict: ``{"video": {...}, "channel": {...}, ...}``."""
    return _read_packaged_toml("weights.toml")


def _default_data_dir() -> Path:
    return Path(platformdirs.user_data_dir("yvi-mcp", appauthor=False))


class Settings(BaseSettings):
    """All runtime settings. Environment variables use the ``YVI_`` prefix (B3)."""

    model_config = SettingsConfigDict(
        env_prefix="YVI_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # blank lines copied from .env.example mean "use the default"
        extra="ignore",
    )

    mode: Literal["live", "fixture"] = "live"
    api_key: SecretStr | None = None  # use .get_secret_value(); never log it
    client_secrets: Path | None = None
    data_dir: Path = Field(default_factory=_default_data_dir)
    read_only: bool = False  # default depends on mode, see _apply_mode_defaults
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_file: Path | None = None
    budget_units: int | None = Field(default=None, ge=0)
    budget_search: int | None = Field(default=None, ge=0)
    quota_model: QuotaModel | None = None
    safe_search: Literal["none", "moderate", "strict"] = "moderate"
    region: str = "IN"
    plan_ttl_minutes: int = Field(default=15, ge=1, le=1440)
    fail: str | None = None
    fixture_user: Literal["default", "empty", "nochannel", "big"] = "default"
    fixture_auth: Literal["ok", "none", "expired", "readonly"] = "ok"
    live_video_id: str = "dQw4w9WgXcQ"

    @model_validator(mode="after")
    def _apply_mode_defaults(self) -> "Settings":
        # NFR-SAFE-5: read-only is on by default in fixture mode, unless set explicitly.
        if "read_only" not in self.model_fields_set:
            self.read_only = self.mode == "fixture"
        return self

    @model_validator(mode="after")
    def _check_budgets(self) -> "Settings":
        # FR-7.4: the daily budget may not exceed the project's allocation.
        quota = load_quota_config(self.quota_model)
        units_limit = quota.limits["units"]
        if self.budget_units is not None and self.budget_units > units_limit:
            raise ValueError(
                f"YVI_BUDGET_UNITS={self.budget_units} exceeds the daily limit of {units_limit} units"
            )
        if self.budget_search is not None:
            limit = quota.limits.get("search")
            if limit is not None and self.budget_search > limit:
                raise ValueError(
                    f"YVI_BUDGET_SEARCH={self.budget_search} exceeds the daily limit of {limit} searches"
                )
        return self

    def quota_config(self) -> QuotaConfig:
        """``quota.toml`` with ``YVI_QUOTA_MODEL`` applied."""
        return load_quota_config(self.quota_model)

    def budgets(self, quota: QuotaConfig | None = None) -> dict[str, int]:
        """Daily budget per bucket: the YVI_BUDGET_* value if set, otherwise the limit."""
        quota = quota or self.quota_config()
        overrides = {"units": self.budget_units, "search": self.budget_search}
        return {
            b: (overrides.get(b) if overrides.get(b) is not None else quota.limits[b]) for b in quota.buckets
        }
