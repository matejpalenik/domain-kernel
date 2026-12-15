"""Reviewed Python contracts. Nothing in the runtime package imports this module."""

from __future__ import annotations

import tomllib
from typing import TYPE_CHECKING, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from pathlib import Path


class Record(BaseModel):
    """Reject unknown fields rather than silently relaxing verification."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True, frozen=True)


class Journey(Record):
    """One current task and the behavior an independent consumer can observe."""

    primary: str
    consumer: str
    lifecycle: str
    errors: list[str]
    advanced: dict[str, str] = Field(default_factory=dict)
    profile: str = "core"


class Planned(Record):
    """Future contractual evidence, excluded from current implementation coverage."""

    owner: int = Field(gt=0)
    consumer: str = Field(pattern=r"^[a-z_]+\.[a-z_]+$")
    target: str = Field(min_length=1)


class Contract(Record):
    """The public package, selected profiles and explicitly reviewed declarations."""

    package: Literal["domain_kernel"]
    target: Literal["1.x"]
    schema_version: Literal[1]
    python: list[str]
    exports: dict[Literal["candidate", "alpha", "experimental", "internal"], list[str]]
    returned: list[str]
    checked_alpha: list[str]
    checked_experimental: list[str]
    removed: dict[str, str]
    planned: dict[str, Planned]
    journeys: dict[str, Journey]
    provisional: dict[str, str]
    internal_methods: list[str]
    extras: dict[str, list[str]]
    values: dict[str, dict[str, str]]
    operations: dict[str, str]

    @classmethod
    def load(cls, *, root: Path) -> Self:
        """Load the inventory and the separately reviewable value and operation tables."""
        folder = root / "development/public_api"
        data = tomllib.loads((folder / "manifest.toml").read_text())
        for table in ("operations", "values"):
            data[table] = tomllib.loads((folder / f"{table}.toml").read_text())
        return cls.model_validate(data)

    @property
    def names(self) -> dict[str, str]:
        """Return the reviewed classification of each installed name."""
        return {name: status for status, names in self.exports.items() for name in names}

    @property
    def checked(self) -> set[str]:
        """Check selected evolving routes without promoting their compatibility status."""
        return set(self.exports["candidate"]).union(self.checked_alpha, self.checked_experimental)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        """Require one classification, a real current consumer and explicit promotion."""
        if len(self.names) != sum(map(len, self.exports.values())):
            raise ValueError("Duplicate export classification")
        if self.removed.keys() & self.names.keys():
            raise ValueError("A removed symbol is still classified as live")
        if not set(self.checked_alpha).issubset(self.exports["alpha"]):
            raise ValueError("Unclassified alpha contract")
        if not set(self.checked_experimental).issubset(self.exports["experimental"]):
            raise ValueError("Unclassified experimental contract")
        if not set(self.returned).issubset(self.names):
            raise ValueError("Unknown returned type")
        if self.planned.keys() & self.journeys.keys():
            raise ValueError("A journey cannot be planned and implemented at once")
        if (
            set(self.provisional) - self.operations.keys()
            or set(self.internal_methods) - self.operations.keys()
        ):
            raise ValueError("Missing provisional or internal operation")
        if any(set(names) - self.names.keys() for names in self.extras.values()):
            raise ValueError("Unclassified extra")
        self._check_routes()
        return self

    def _check_routes(self) -> None:
        for task, route in self.journeys.items():
            for operation in (route.primary, *route.advanced):
                if operation not in self.operations and operation not in self.values:
                    msg = f"{task} has no implemented contract for {operation}"
                    raise ValueError(msg)
            if not all(route.advanced.values()) or not route.lifecycle or not route.consumer:
                msg = f"Missing evidence or advanced purpose for {task}"
                raise ValueError(msg)
            if set(route.errors) - self.names.keys() - {"TypeError", "ValueError"}:
                msg = f"Unknown public error for {task}"
                raise ValueError(msg)
