"""Redacted, detached inspection of captured client settings."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum, unique
from typing import TYPE_CHECKING, Literal

from domain_kernel.shared.errors.database_schema_error import DatabaseSchemaError

if TYPE_CHECKING:
    from pathlib import Path


@unique
class ConfigurationSource(StrEnum):
    """Origin of the captured settings."""

    DEFAULTS = "defaults"
    PYTHON = "python"
    TOML = "toml"


@unique
class DatabaseInitialization(StrEnum):
    """Owner of schema preparation for the selected persistence capability."""

    AUTOMATIC = "automatic"
    EXPLICIT = "explicit"


@dataclass(frozen=True, kw_only=True)
class ConfigurationSetting:
    """A redacted display value and its setting path."""

    path: tuple[str, ...]
    value: str


@dataclass(frozen=True, kw_only=True)
class ConfigurationReport:
    """Safe configuration snapshot for inspection."""

    source: ConfigurationSource
    source_path: Path | None
    base_dir: Path
    database_initialization: DatabaseInitialization
    settings: tuple[ConfigurationSetting, ...]
    integrations: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DatabaseInspection:
    """Detached findings for the configured SQLite database at inspection time.

    Only a ready result establishes a complete, readable generation. An unavailable
    result means the SDK could not safely inspect the selected location.
    """

    status: Literal["ready", "uninitialized", "incompatible", "unavailable"]
    code: str
    recovery_guidance: str
    schema_version: str | None = None
    generation: str | None = None
    record_versions: tuple[tuple[str, int], ...] = ()
    record_family: str | None = None
    record_id: str | None = None
    record_version: int | None = None
    codec_version: int | None = None


class DatabaseCompatibilityError(DatabaseSchemaError):
    """An operation requires initialization, compatible records or safe access."""

    inspection: DatabaseInspection
    record_family: str | None
    record_id: str | None
    recovery_guidance: str

    def __init__(self, *, inspection: DatabaseInspection) -> None:
        """Expose the same safe diagnostic available through database inspection."""
        super().__init__(
            message=inspection.recovery_guidance,
            code=inspection.code,
            retryable=inspection.code == "database_busy",
        )
        self.inspection = inspection
        self.record_family = inspection.record_family
        self.record_id = inspection.record_id
        self.recovery_guidance = inspection.recovery_guidance
