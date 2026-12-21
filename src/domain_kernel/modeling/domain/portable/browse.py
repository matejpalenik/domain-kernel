"""Synchronous lookups and release-bound navigation over validated revisions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from functools import cached_property
from typing import TYPE_CHECKING, overload

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.errors.definition_not_found_error import DefinitionNotFoundError
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.process import Process
from domain_kernel.shared.domain.entities.concept import Concept
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.errors.definition_kind_mismatch_error import (
    DefinitionKindMismatchError,
)
from domain_kernel.shared.domain.policies.lookup_naming_policy import LookupNamingPolicy
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.page import Page
from domain_kernel.shared.domain.value_objects.page_cursor import PageCursor
from domain_kernel.shared.domain.value_objects.process_definition import ProcessDefinition
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.unit_definition import UnitDefinition
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.release_values import ModelContent
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion

type Edge = Definition[RelationshipDefinition]


def _concept(item: Definition) -> Concept:
    view = Definition.typed_definition(value=item, body_type=ConceptDefinition, view_type=Concept)
    if not isinstance(view, Concept):
        raise DefinitionKindMismatchError
    return view


def _process(item: Definition) -> Process:
    view = Definition.typed_definition(value=item, body_type=ProcessDefinition, view_type=Process)
    if not isinstance(view, Process):
        raise DefinitionKindMismatchError
    return view


class DetachedReads(ABC):
    """Browse an exact release without fetching additional data."""

    @property
    @abstractmethod
    def content(self) -> ModelContent:
        """Return materialized revisions."""

    @property
    @abstractmethod
    def model_version(self) -> ModelVersion:
        """Identify the inspected release."""

    @cached_property
    def concepts(self) -> tuple[Concept, ...]:
        """Return active concepts in canonical order."""
        return tuple(
            _concept(item)
            for item in self.content.definitions
            if isinstance(item.body, ConceptDefinition)
        )

    @cached_property
    def processes(self) -> tuple[Process, ...]:
        """Return active descriptive processes."""
        return tuple(
            _process(item)
            for item in self.content.definitions
            if isinstance(item.body, ProcessDefinition)
        )

    @cached_property
    def units(self) -> tuple[Definition[UnitDefinition], ...]:
        """Return active units with support for this revision."""
        return tuple(
            Definition.typed_definition(
                value=item, body_type=UnitDefinition, view_type=Definition[UnitDefinition]
            )
            for item in self.content.definitions
            if isinstance(item.body, UnitDefinition)
        )

    @cached_property
    def relationships(self) -> tuple[Edge, ...]:
        """Return active relationships, retaining directional bounds and external pins."""
        return tuple(
            Definition.typed_definition(
                value=item,
                body_type=RelationshipDefinition,
                view_type=Definition[RelationshipDefinition],
            )
            for item in self.content.definitions
            if isinstance(item.body, RelationshipDefinition)
        )

    def _lookup(self, *, name: str | None, key: DefinitionId | None) -> Definition:
        LookupNamingPolicy.require_selector(name=name, item_id=key, id_type=DefinitionId)
        for item in (*self.content.definitions, *self.content.retired_definitions):
            if item.id == key or item.name == name:
                return item
        raise DefinitionNotFoundError

    @overload
    def get_definition(self, *, name: str, definition_id: None = None) -> Definition: ...

    @overload
    def get_definition(self, *, definition_id: DefinitionId, name: None = None) -> Definition: ...

    def get_definition(
        self, *, name: str | None = None, definition_id: DefinitionId | None = None
    ) -> Definition:
        """Select one active or retired revision by exactly one name or nominal ID."""
        return self._lookup(name=name, key=definition_id)

    @overload
    def get_concept(self, *, name: str, concept_id: None = None) -> Concept: ...

    @overload
    def get_concept(self, *, concept_id: DefinitionId, name: None = None) -> Concept: ...

    def get_concept(
        self, *, name: str | None = None, concept_id: DefinitionId | None = None
    ) -> Concept:
        """Return one exact concept, including any tombstone and replacements."""
        return _concept(self._lookup(name=name, key=concept_id))

    @overload
    def get_process(self, *, name: str, process_id: None = None) -> Process: ...

    @overload
    def get_process(self, *, process_id: DefinitionId, name: None = None) -> Process: ...

    def get_process(
        self, *, name: str | None = None, process_id: DefinitionId | None = None
    ) -> Process:
        """Select an active or retired descriptive process."""
        return _process(self._lookup(name=name, key=process_id))

    def _endpoint(self, concept: Concept | None) -> DefinitionId | None:
        if concept is None:
            return None
        RuntimeTypeValidation.require_exact(value=concept, expected=Concept, field="Endpoint")
        if concept.scope != self.model_version.scope:
            raise ScopeMismatchError
        if concept.status is not DefinitionStatus.APPROVED or concept not in self.concepts:
            raise StaleStateError(message="Select the exact active concept from this release.")
        return concept.id

    @overload
    def list_relationships(
        self,
        *,
        concept: Concept,
        source: None = None,
        target: None = None,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[Edge]: ...

    @overload
    def list_relationships(
        self,
        *,
        concept: None = None,
        source: Concept | None = None,
        target: Concept | None = None,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[Edge]: ...

    def list_relationships(
        self,
        *,
        concept: Concept | None = None,
        source: Concept | None = None,
        target: Concept | None = None,
        limit: int = 50,
        cursor: PageCursor | None = None,
    ) -> Page[Edge]:
        """Page active edges by either endpoint or by the intersection of directional filters."""
        if type(limit) is not int or limit < 1:
            raise ValueError("Supply a positive integer page size")
        if concept is not None and (source is not None or target is not None):
            raise ValueError("Use either a concept or directional filters")
        either, start, end = (self._endpoint(value) for value in (concept, source, target))
        matches = tuple(
            edge
            for edge in self.relationships
            if (
                either is None
                or either in (edge.body.source_concept_id, edge.body.target_concept_id)
            )
            and (start is None or start == edge.body.source_concept_id)
            and (end is None or end == edge.body.target_concept_id)
        )
        query = (
            self.model_version.content_hash.value,
            *(key.value if key else None for key in (either, start, end)),
        )
        return _page(edges=matches, query=query, limit=limit, cursor=cursor)


def _page(
    *, edges: tuple[Edge, ...], query: tuple[str | None, ...], limit: int, cursor: PageCursor | None
) -> Page[Edge]:
    def token(position: int) -> PageCursor:
        binding = Hashing.hash_json(value=(query, position))
        return PageCursor(value=f"{position}.{binding.value}")

    offset = 0
    if cursor is not None:
        RuntimeTypeValidation.require_exact(
            value=cursor, expected=PageCursor, field="Relationship cursor"
        )
        prefix = cursor.value.partition(".")[0]
        if not prefix.isdecimal() or len(prefix) > len(str(len(edges))):
            raise ValueError("Use a cursor from this relationship query")
        offset = int(prefix)
        if not 0 < offset < len(edges) or cursor != token(offset):
            raise ValueError("Use a cursor from this relationship query")
    end = offset + limit
    return Page(items=edges[offset:end], next_cursor=token(end) if end < len(edges) else None)
