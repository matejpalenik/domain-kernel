"""Pure acceptance, structural validation and readiness policies."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.release_values import ReadinessCheck
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.diagnostics.issue_severity import IssueSeverity
from domain_kernel.shared.domain.enums.check_outcome import CheckOutcome
from domain_kernel.shared.domain.enums.check_requirement import CheckRequirement
from domain_kernel.shared.domain.policies.shape_graph_validation_policy import (
    ShapeGraphValidationPolicy,
)
from domain_kernel.shared.domain.policies.shape_traversal_policy import ShapeTraversalPolicy
from domain_kernel.shared.domain.value_objects.acceptance_check_definition import (
    AcceptanceCheckDefinition,
)
from domain_kernel.shared.domain.value_objects.acceptance_check_result import AcceptanceCheckResult
from domain_kernel.shared.domain.value_objects.distinct_definitions_check import (
    DistinctDefinitionsCheck,
)
from domain_kernel.shared.domain.value_objects.manual_criterion import ManualCriterion
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.types.acceptance_predicate import AcceptancePredicate
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
    from domain_kernel.shared.domain.value_objects.quantity_required_check import (
        QuantityRequiredCheck,
    )
    from domain_kernel.shared.identifiers.content_hash import ContentHash

VALIDATOR_FINGERPRINT = "core-1"
_EVALUATOR_HASH = Hashing.hash_json(value={"model_acceptance": 1})


def validator_fingerprint(*, semantic: Sequence[str]) -> str:
    """Identify the core and ordered semantic validators captured in a report."""
    return (
        Hashing.hash_json(value=(VALIDATOR_FINGERPRINT, semantic)).value
        if semantic
        else VALIDATOR_FINGERPRINT
    )


class AcceptancePolicy:
    """Verify bounded checks over the same revisions in a preparation or portable release."""

    @staticmethod
    def evaluate_definitions(
        *, definitions: Sequence[Definition], candidate_hash: ContentHash
    ) -> tuple[AcceptanceCheckResult, ...]:
        """Evaluate the same local predicates for a workspace or a detached release."""
        active = {item.id: item for item in definitions if item.status is DefinitionStatus.APPROVED}
        results: list[AcceptanceCheckResult] = []
        for item in active.values():
            if not isinstance(item.body, AcceptanceCheckDefinition):
                continue
            outcome, message = AcceptancePolicy._evaluate_predicate(
                predicate=item.body.predicate, definitions=active
            )
            issues = (
                ()
                if not message
                else (
                    Issue(
                        code=f"acceptance_{outcome.value}",
                        path=("definitions", item.id.value),
                        message=message,
                        severity=IssueSeverity.ERROR
                        if item.body.requirement is CheckRequirement.REQUIRED
                        else IssueSeverity.WARNING,
                    ),
                )
            )
            results.append(
                AcceptanceCheckResult(
                    definition_id=item.id,
                    candidate_hash=candidate_hash,
                    evaluator_fingerprint=_EVALUATOR_HASH,
                    outcome=outcome,
                    issues=issues,
                )
            )
        return tuple(results)

    @staticmethod
    def _quantity_closure(
        *,
        structure: DefinitionId,
        definitions: Mapping[DefinitionId, Definition],
    ) -> tuple[Issue, ...]:
        """Check the local shape graph reachable from the structured quantity."""
        bodies: dict[DefinitionReference, DefinitionBody] = {}
        outstanding: list[DefinitionReference] = [structure]
        while outstanding:
            item = outstanding.pop()
            if not isinstance(item, DefinitionId) or item in bodies:
                continue
            definition = definitions.get(item)
            if definition is None:
                continue
            bodies[item] = definition.body
            outstanding.extend(
                edge.target for edge in ShapeTraversalPolicy.shape_references(body=definition.body)
            )
        return ShapeGraphValidationPolicy.validate_body_graph(bodies=bodies)

    @staticmethod
    def _distinct(
        *, predicate: DistinctDefinitionsCheck, definitions: Mapping[DefinitionId, Definition]
    ) -> tuple[CheckOutcome, str]:
        """Compare the identities of two active local definitions."""
        if not isinstance(predicate.left, DefinitionId) or not isinstance(
            predicate.right, DefinitionId
        ):
            return CheckOutcome.UNSUPPORTED, "Materialize the exact non-local check targets"
        if predicate.left not in definitions or predicate.right not in definitions:
            return CheckOutcome.UNKNOWN, "Resolve both checked identities in the candidate"
        if predicate.left == predicate.right:
            return CheckOutcome.FAIL, "The check resolves both sides to the same identity"
        return CheckOutcome.PASS, ""

    @staticmethod
    def _quantity(
        *, predicate: QuantityRequiredCheck, definitions: Mapping[DefinitionId, Definition]
    ) -> tuple[CheckOutcome, str]:
        """Evaluate whether the candidate supplies a quantity with a valid unit vocabulary."""
        if not isinstance(predicate.structure, DefinitionId):
            return CheckOutcome.UNSUPPORTED, "Materialize the exact non-local structured value"
        target = definitions.get(predicate.structure)
        if target is None:
            return CheckOutcome.UNKNOWN, "Resolve the checked quantity in the candidate"
        if not isinstance(target.body, StructuredValueDefinition) or target.body.quantity is None:
            return CheckOutcome.FAIL, "Use a structured value with a validated quantity binding"
        if AcceptancePolicy._quantity_closure(
            structure=predicate.structure, definitions=definitions
        ):
            return (
                CheckOutcome.FAIL,
                "Resolve the quantity's closed unit vocabulary and active units",
            )
        return CheckOutcome.PASS, ""

    @staticmethod
    def _evaluate_predicate(
        *,
        predicate: AcceptancePredicate,
        definitions: Mapping[DefinitionId, Definition],
    ) -> tuple[CheckOutcome, str]:
        """Evaluate a supported predicate or defer a manual criterion to review."""
        if isinstance(predicate, ManualCriterion):
            return CheckOutcome.UNKNOWN, "This criterion requires recorded human judgment"
        if isinstance(predicate, DistinctDefinitionsCheck):
            return AcceptancePolicy._distinct(predicate=predicate, definitions=definitions)
        return AcceptancePolicy._quantity(predicate=predicate, definitions=definitions)

    @staticmethod
    def evaluate_acceptance(
        *,
        definitions: Sequence[Definition],
        results: Sequence[AcceptanceCheckResult],
        candidate_hash: ContentHash,
    ) -> tuple[tuple[ReadinessCheck, ...], tuple[Issue, ...]]:
        """Convert the candidate's bound acceptance results into readiness checks and blockers."""
        captured = {item.definition_id: item for item in results}
        expected = {
            item.id: item.body
            for item in definitions
            if isinstance(item.body, AcceptanceCheckDefinition)
        }
        if (
            len(captured) != len(results)
            or set(expected) != set(captured)
            or any(
                result.candidate_hash != candidate_hash
                or result.evaluator_fingerprint != _EVALUATOR_HASH
                for result in results
            )
        ):
            return (), (
                Issue(
                    code="invalid_acceptance_binding",
                    path=("acceptance",),
                    message="Validate exactly the acceptance definitions in this candidate",
                ),
            )
        checks: list[ReadinessCheck] = []
        blockers: list[Issue] = []
        for identifier, body in expected.items():
            outcome = captured[identifier].outcome
            required = body.requirement is CheckRequirement.REQUIRED
            passed = outcome is CheckOutcome.PASS
            checks.append(
                ReadinessCheck(
                    code=f"acceptance_{outcome.value}",
                    required=required,
                    passed=passed,
                    resource_labels=(body.statement.value,),
                    message=body.statement.value,
                )
            )
            if required and not passed:
                blockers.append(
                    Issue(
                        code=f"acceptance_{outcome.value}",
                        path=("definitions", identifier.value),
                        message="Resolve or explicitly revise the required acceptance check",
                    )
                )
        return tuple(checks), tuple(blockers)
