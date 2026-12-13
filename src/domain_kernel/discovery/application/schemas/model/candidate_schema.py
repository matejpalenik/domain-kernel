"""Discovery candidate schema."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.model.clarification import Clarification
from domain_kernel.discovery.application.schemas.model.concept import Concept
from domain_kernel.discovery.application.schemas.model.record import _Record
from domain_kernel.discovery.application.schemas.model.relationship import Relationship


class CandidateSchema(_Record):
    """The versioned schema candidates examined by the independent review stage."""

    concepts: list[Concept]
    relationships: list[Relationship]
    questions: list[Clarification]
