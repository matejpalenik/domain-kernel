"""Discovery mapping."""

from __future__ import annotations

from typing import Literal

from domain_kernel.discovery.application.schemas.evidence.citation import _Citation
from domain_kernel.discovery.application.schemas.evidence.text import _Text
from domain_kernel.discovery.application.schemas.model.record import _Record


class Mapping(_Record):
    """One unapproved correspondence from a shortlisted pair."""

    pair: _Citation
    relation: Literal["equivalent", "broader", "narrower", "related"]
    reason: _Text
