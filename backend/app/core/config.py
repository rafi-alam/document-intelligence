"""Application settings, read from environment variables."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

from app.extraction.types import HEADER_FIELDS

MEGABYTE = 1024 * 1024


def _split(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    environment: Literal["development", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "document_intelligence"
    postgres_user: str = "document_intelligence"
    postgres_password: SecretStr

    redis_url: str = "redis://localhost:6379/0"

    # Comma-separated list of web addresses allowed to call the API from a browser.
    cors_origins: str = "http://localhost:3000"

    upload_dir: Path = Path("/data/uploads")
    max_file_size_mb: int = Field(default=200, gt=0)
    max_files_per_upload: int = Field(default=20, gt=0)
    max_request_size_mb: int = Field(default=1000, gt=0)

    # How long a sign-in lasts.
    session_hours: int = Field(default=12, gt=0, le=24 * 30)

    # Text extraction.
    ocr_languages: str = Field(default="eng", pattern=r"^[A-Za-z_]+(\+[A-Za-z_]+)*$")
    ocr_threads: int = Field(default=4, gt=0)
    ocr_dpi: int = Field(default=300, ge=100, le=600)
    # For one reading. A poor page is read up to six times, which must fit within
    # job_stale_after_seconds.
    ocr_page_timeout_seconds: int = Field(default=60, gt=0)
    # Pages below this confidence (0 to 1) are flagged for a person to check.
    ocr_review_confidence: float = Field(default=0.75, ge=0, le=1)
    max_pages: int = Field(default=5000, gt=0)
    max_spreadsheet_rows: int = Field(default=500_000, gt=0)

    # Language model that finds the invoices. Any provider with an OpenAI-style chat API works.
    # Without a key, documents are only turned into text.
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_model: str = "gemini-3.5-flash-lite"
    # Empty leaves it to the model. Copying printed text needs little reasoning.
    llm_reasoning_effort: Literal["", "none", "minimal", "low", "medium", "high"] = "low"
    # How much text goes into one request. Lower it for models with small limits.
    llm_part_characters: int = Field(default=12_000, ge=1000)
    # One request may take the timeout plus the patience, twice if the answer needs a repair.
    # Together that must stay within job_stale_after_seconds.
    llm_timeout_seconds: int = Field(default=90, gt=0)
    llm_patience_seconds: int = Field(default=120, ge=0)

    # Folder with the model for semantic search. The Dockerfile puts it there.
    search_model_dir: Path = Path("/opt/search-model")

    # Checks on the invoices that were found.
    # Comma-separated. An invoice without one of these is reported.
    validation_required_fields: str = "invoice_number,invoice_date,supplier_name,currency,total"
    # Differences up to this count as rounding. For a currency with two decimals; it is scaled for
    # others, so 0.01 means 1 yen.
    validation_amount_tolerance: Decimal = Field(default=Decimal("0.01"), ge=0)
    # Tax above this share of the subtotal is questioned. 0.5 means 50%.
    validation_max_tax_rate: Decimal = Field(default=Decimal("0.5"), gt=0)

    # Background jobs.
    job_max_attempts: int = Field(default=3, gt=0)
    # A running job that has shown no progress for this long is treated as lost.
    job_stale_after_seconds: int = Field(default=600, gt=0)

    @field_validator("validation_required_fields")
    @classmethod
    def _check_field_names(cls, value: str) -> str:
        if unknown := set(_split(value)) - HEADER_FIELDS.keys():
            raise ValueError(f"unknown fields: {', '.join(sorted(unknown))}")
        return value

    @property
    def required_field_names(self) -> tuple[str, ...]:
        return tuple(_split(self.validation_required_fields))

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key.get_secret_value().strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return _split(self.cors_origins)

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * MEGABYTE

    @property
    def max_request_size_bytes(self) -> int:
        return self.max_request_size_mb * MEGABYTE


@lru_cache
def get_settings() -> Settings:
    return Settings()
