"""Approved content at an exact revision, addressed by an alias or authorized pin."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
    from domain_kernel.shared.domain.value_objects.authored_content import AuthoredContent


@dataclass(frozen=True, slots=True, kw_only=True)
class ContextDefinition:
    """Approved content at an exact revision, addressed by an alias or authorized pin."""

    reference: DefinitionReference
    revision: int
    content: AuthoredContent
