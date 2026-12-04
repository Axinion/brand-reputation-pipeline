"""Validated configuration. Explicit environment values override defaults; no implicit .env loading."""

import os
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ROOT = Path(__file__).resolve().parent


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    brand: str = Field(default="Netflix", pattern=r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,63}$")
    keywords: tuple[str, ...] = ("Netflix",)
    language: Literal["en"] = "en"
    timezone: str = "UTC"
    mode: Literal["demo", "live"] = "demo"
    db_path: Path = ROOT / "runtime/demo/mentions.db"
    output_dir: Path = ROOT / "runtime/demo/reports"
    source_limit: int = Field(default=100, ge=1, le=1000)
    batch_size: int = Field(default=16, ge=1, le=128)
    max_tokens: int = Field(default=256, ge=8, le=512)
    threshold: float = Field(default=0.0, ge=0, le=1)
    device: Literal["cpu", "mps", "cuda"] = "cpu"
    model_id: str = "cardiffnlp/twitter-roberta-base-sentiment-latest"
    model_revision: str = "3216a57f2a0d9c45a2e6c20157c20c49fb4bf9c7"  # pragma: allowlist secret -- public model commit
    enabled_sources: tuple[str, ...] = ()
    data_rights_confirmed: bool = False
    permissions_path: Path = ROOT / "pipeline/source_permissions.json"
    alerts_enabled: bool = False
    aspects_enabled: bool = False
    freshness_hours: int = Field(default=192, ge=1, le=8760)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @field_validator("db_path", "output_dir", "permissions_path", mode="before")
    @classmethod
    def absolute_path(cls, value: str | Path) -> Path:
        p = Path(value).expanduser()
        return (ROOT / p).resolve() if not p.is_absolute() else p.resolve()

    @model_validator(mode="after")
    def compatible(self):
        if not self.keywords or any(not x.strip() for x in self.keywords):
            raise ValueError("keywords must be nonempty")
        if self.mode == "demo" and self.aspects_enabled:
            raise ValueError("keyless demo cannot download real aspect weights; use model smoke")
        if self.mode == "demo" and (self.enabled_sources or self.alerts_enabled):
            raise ValueError("demo prohibits external sources and alerts")
        if self.enabled_sources and not self.data_rights_confirmed:
            raise ValueError("source access requires explicit rights confirmation")
        if set(self.enabled_sources) - {"news"}:
            raise ValueError("only authorized NewsAPI adapter is currently enabled")
        if self.mode == "live" and "demo" in self.db_path.parts:
            raise ValueError("live data requires a separate database path")
        return self

    @classmethod
    def from_env(cls, **overrides):
        values = {}
        aliases = {"brand": "BRAND_NAME"}
        for name in cls.model_fields:
            key = aliases.get(name, name.upper())
            if key in os.environ:
                value = os.environ[key]
                values[name] = (
                    tuple(x.strip() for x in value.split(",") if x.strip())
                    if name in {"keywords", "enabled_sources"}
                    else value
                )
        if "brand" in values and "keywords" not in values:
            values["keywords"] = (values["brand"],)
        values.update(overrides)
        return cls(**values)


# Compatibility constants. Source credentials are only read by the source adapter.
BRAND_NAME = os.getenv("BRAND_NAME", "Netflix")
BRAND_KEYWORDS = [BRAND_NAME]
REDDIT_SUBREDDITS = (
    ["netflix", "television", "movies", "cordcutters"] if BRAND_NAME == "Netflix" else []
)
GOOGLE_PLAY_APP_ID = "com.netflix.mediaclient" if BRAND_NAME == "Netflix" else ""
APP_STORE_APP_ID = "363590051" if BRAND_NAME == "Netflix" else ""
APP_STORE_APP_NAME = "netflix" if BRAND_NAME == "Netflix" else ""
DB_PATH = os.getenv("DB_PATH", str(ROOT / "runtime/demo/mentions.db"))
