"""Reviewed Python contracts. Nothing in the runtime package imports this module."""

from __future__ import annotations

import tomllib
from typing import TYPE_CHECKING, Annotated, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from pathlib import Path


class Record(BaseModel):
    """Reject unknown fields rather than silently relaxing verification."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", strict=True, frozen=True, validate_default=True
    )


type ConsumerName = Annotated[str, Field(pattern=r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$")]


class Journey(Record):
    """One current task and the behavior an independent consumer can observe."""

    primary: str
    consumer: ConsumerName
    lifecycle: str
    errors: list[str]
    advanced: dict[str, str] = Field(default_factory=dict)
    profile: str = "core"


class Planned(Record):
    """Future contractual evidence, excluded from current implementation coverage."""

    owner: int = Field(gt=0)
    consumer: ConsumerName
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
    implementations: dict[str, str]
    runners: dict[str, str]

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

    def consumers_for(self, *, profile: str) -> dict[str, tuple[str, ...]]:
        """Group executable scenarios once per script in their installed profile."""
        programs: dict[str, set[str]] = {}
        for route in self.journeys.values():
            module, scenario = route.consumer.split(".")
            if self.runners.get(module) != route.profile:
                msg = f"unregistered installed consumer {route.consumer} for {route.profile}"
                raise ValueError(msg)
            if route.profile == profile:
                programs.setdefault(module, set()).add(scenario)
        return {name: tuple(sorted(scenarios)) for name, scenarios in programs.items()}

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
        self._check_reservations()
        self._check_routes()
        return self

    def _check_reservations(self) -> None:
        """Reserve distinct planned checks while allowing shared implemented journeys."""
        reserved: dict[str, str] = {}
        for task, owner, consumer in (
            ("ontology_inspection", 96, "ontology.inspect"),
            ("owl", 120, "exchange.owl"),
            ("reasoning", 123, "ontology.reasoning"),
            ("pack_authoring", 124, "packs.authoring"),
            ("ontology_conversion", 125, "ontology.conversion"),
            ("pack_upgrade", 126, "packs.upgrade"),
        ):
            reserved[consumer] = task
            route = self.planned.get(task) or self.journeys.get(task)
            if route is None:
                msg = f"missing planned journey {task}"
                raise ValueError(msg)
            if isinstance(route, Planned) and route.owner != owner:
                msg = f"{task} expected owner {owner}, found {route.owner}"
                raise ValueError(msg)
            if route.consumer != consumer:
                msg = f"{task} expected consumer {consumer}, found {route.consumer}"
                raise ValueError(msg)

        for task, plan in self.planned.items():
            previous = reserved.setdefault(plan.consumer, task)
            if previous != task:
                self._conflict(consumer=plan.consumer, first=previous, second=task)
        for task, current in self.journeys.items():
            if reserved.get(current.consumer, task) != task:
                self._conflict(
                    consumer=current.consumer, first=reserved[current.consumer], second=task
                )

    @staticmethod
    def _conflict(*, consumer: str, first: str, second: str) -> None:
        tasks = " and ".join(sorted((first, second)))
        message = f"Reserved consumer {consumer} shared by {tasks}"
        raise ValueError(message)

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
