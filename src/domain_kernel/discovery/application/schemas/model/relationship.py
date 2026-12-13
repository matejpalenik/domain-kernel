"""Discovery relationship."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.model.concept import Concept
from domain_kernel.discovery.application.schemas.model.name import _Name


class Relationship(Concept):
    """A directed relationship between approved or proposed concepts."""

    source: _Name
    target: _Name
