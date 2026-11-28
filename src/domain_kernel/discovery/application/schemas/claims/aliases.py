"""Discovery aliases."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.alias import Alias
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Aliases(ClosedRecord):
    """Conservative identity proposals across document sections."""

    aliases: list[Alias]
