"""Require receivers to apply an approved half-open validity period."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class EffectiveIntervalObligation:
    """Check the applicability instant against this revision's reviewed interval."""

    owner: PinnedDefinitionReference
    valid_from: datetime | None
    valid_until: datetime | None
    kind: Literal["effective_interval"] = field(default="effective_interval", init=False)

    def __post_init__(self) -> None:
        """Only explicit effective intervals admit a mechanical receiver check."""
        if type(self.owner) is not PinnedDefinitionReference:
            raise TypeError("Select an exact owner")
        if self.valid_from is None and self.valid_until is None:
            raise ValueError("Provide at least one effective bound")
        for bound in (self.valid_from, self.valid_until):
            if bound is not None and (type(bound) is not datetime or bound.utcoffset() is None):
                raise ValueError("Use timezone-aware bounds")
        if (
            self.valid_from is not None
            and self.valid_until is not None
            and self.valid_until <= self.valid_from
        ):
            raise ValueError("Use a nonempty half-open interval")
