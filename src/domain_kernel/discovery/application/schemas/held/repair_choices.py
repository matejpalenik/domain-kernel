"""Discovery repair choices."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.held.repair_choice import RepairChoice


class RepairChoices(ClosedRecord):
    """The provider's proposed repairs."""

    choices: list[RepairChoice]
