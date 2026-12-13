"""Discovery witness."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.evidence.citation import _Citation
from domain_kernel.discovery.application.schemas.evidence.text import _Text
from domain_kernel.discovery.application.schemas.model.record import _Record


class Witness(_Record):
    """An exact source quotation and its issued passage index."""

    citation: _Citation
    quote: _Text
