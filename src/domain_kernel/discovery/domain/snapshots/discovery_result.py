"""Discovery discovery result."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.value_objects.discovery_failure import DiscoveryFailure
from domain_kernel.discovery.domain.value_objects.discovery_prompt import DiscoveryPrompt
from domain_kernel.discovery.domain.value_objects.interpretation_context import (
    InterpretationContext,
)
from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, kw_only=True)
class DiscoveryResult:
    """A detached checkpoint of the discovered work and review queue."""

    id: DiscoveryRunId
    scope: ModelScope
    version: int
    status: RunStatus
    failures: Sequence[DiscoveryFailure]
    discovery_id: DiscoveryDraftId | None
    reconciliation_id: AlignmentId | None
    context: InterpretationContext
    prompt: DiscoveryPrompt
    parent_run_id: DiscoveryRunId | None = None

    def __post_init__(self) -> None:
        """Bind output and failures to the captured run context."""
        RuntimeTypeValidation.require_exact(value=self.id, expected=DiscoveryRunId, field="Run ID")
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Run scope"
        )
        RuntimeTypeValidation.require_exact(value=self.version, expected=int, field="Run version")
        RuntimeTypeValidation.require_exact(
            value=self.status, expected=RunStatus, field="Run status"
        )
        RuntimeTypeValidation.require_exact(
            value=self.context, expected=InterpretationContext, field="Context"
        )
        RuntimeTypeValidation.require_exact(
            value=self.prompt, expected=DiscoveryPrompt, field="Prompt"
        )
        if self.parent_run_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.parent_run_id, expected=DiscoveryRunId, field="Parent discovery run"
            )
            if self.parent_run_id == self.id:
                raise ValueError("Link continuation to an earlier run.")

        if self.version < 1 or self.context.scope != self.scope:
            raise ValueError("Use a positive run version and the exact model scope.")

        if self.discovery_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.discovery_id, expected=DiscoveryDraftId, field="Draft ID"
            )

        if self.reconciliation_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.reconciliation_id, expected=AlignmentId, field="Alignment ID"
            )
            if self.discovery_id is None:
                raise ValueError("Bind reconciliation to its extracted draft.")

        errors = SequenceValidation.snapshot_sequence(
            items=self.failures, item_type=DiscoveryFailure, field="Failures"
        )
        if any(
            item.source is not None and item.source.project_id != self.scope.project_id
            for item in errors
        ):
            raise ValueError("Use source failures scoped to this discovery project.")

        object.__setattr__(self, "failures", errors)
