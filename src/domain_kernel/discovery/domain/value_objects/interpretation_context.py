"""Discovery interpretation context."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.modeling.domain.models import ReferencePackPin
    from domain_kernel.shared.domain.entities.definition import Definition


@dataclass(frozen=True, kw_only=True)
class InterpretationContext:
    """The inspected model and its exact approved context for interpretation."""

    scope: ModelScope
    model_description: str
    workspace_revision: int
    approved_definitions: Sequence[Definition] = ()
    reference_pack: ReferencePackPin | None = None
    baseline: ModelVersion | None = None
    dependencies: Sequence[ModelVersion] = ()

    def __post_init__(self) -> None:
        """Snapshot the inspected definition and dependency lists."""
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Interpretation scope"
        )
        TextValidation.require_text(value=self.model_description, field="Model description")
        RuntimeTypeValidation.require_exact(
            value=self.workspace_revision, expected=int, field="Workspace revision"
        )
        if not SequenceValidation.is_non_string_sequence(value=self.approved_definitions) or any(
            item.scope != self.scope for item in self.approved_definitions
        ):
            raise TypeError("Use approved definitions from this model")

        object.__setattr__(self, "approved_definitions", tuple(self.approved_definitions))
        object.__setattr__(
            self,
            "dependencies",
            SequenceValidation.snapshot_sequence(
                items=self.dependencies, item_type=ModelVersion, field="Dependencies"
            ),
        )
