"""Identity and declared capabilities of a whole discovery strategy."""

from dataclasses import dataclass

from domain_kernel.discovery.domain.enums.reinvocation_safety import ReinvocationSafety
from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.modeling.domain.enums.definition_kind import DefinitionKind
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.validators.text_validation import TextValidation


@dataclass(frozen=True, slots=True, kw_only=True)
class PipelineDescriptor:
    """Version the strategy separately from its SDK contract."""

    name: str
    version: str
    kinds: tuple[DefinitionKind, ...]
    contract_major: int = 1
    reinvocation_safety: ReinvocationSafety | None = None

    def __post_init__(self) -> None:
        """Require one exact, nonempty inventory and a versioned identity."""
        TextValidation.require_text(value=self.name, field="Pipeline name")
        TextValidation.require_text(value=self.version, field="Pipeline version")
        if type(self.contract_major) is not int or self.contract_major < 1:
            raise ValueError("Use a positive integer contract major.")
        if (
            type(self.kinds) is not tuple
            or not self.kinds
            or any(type(kind) is not DefinitionKind for kind in self.kinds)
            or len(set(self.kinds)) != len(self.kinds)
        ):
            raise ValueError("Declare each supported definition kind once.")
        if (
            self.reinvocation_safety is not None
            and type(self.reinvocation_safety) is not ReinvocationSafety
        ):
            raise TypeError("Use a typed reinvocation declaration.")

    @property
    def declares_safe(self) -> bool:
        """Identify an explicit declaration without granting execution authority."""
        return self.reinvocation_safety is ReinvocationSafety.SAFE

    def require_compatible(self) -> None:
        """Refuse an incompatible descriptor before invoking a strategy."""
        if self.contract_major != 1:
            raise ProposalValidationError(
                issue=Issue(
                    code="contract_major",
                    path=("descriptor", "contract_major"),
                    message="Use discovery contract major 1.",
                )
            )
