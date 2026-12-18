"""Contract checks that precede strategy entry."""

import pytest

import domain_kernel as dk


def test_omitted_safety_and_known_incompatible_major() -> None:
    descriptor = dk.PipelineDescriptor(
        name="supplier", version="1", kinds=(dk.DefinitionKind.CONCEPT,)
    )
    assert descriptor.contract_major == 1
    assert not descriptor.declares_safe
    descriptor.require_compatible()
    incompatible = dk.PipelineDescriptor(
        name="supplier", version="1", kinds=descriptor.kinds, contract_major=2
    )
    with pytest.raises(dk.ProposalValidationError, match="contract_major"):
        incompatible.require_compatible()


@pytest.mark.parametrize("safety", list(dk.ReinvocationSafety))
def test_only_explicit_safety_is_a_positive_declaration(safety: dk.ReinvocationSafety) -> None:
    descriptor = dk.PipelineDescriptor(
        name="rules", version="2", kinds=tuple(dk.DefinitionKind), reinvocation_safety=safety
    )
    assert descriptor.declares_safe is (safety is dk.ReinvocationSafety.SAFE)


def test_strategy_must_declare_a_closed_nonempty_capability_set() -> None:
    concept = dk.DefinitionKind.CONCEPT
    for kinds in ((), (concept, concept)):
        with pytest.raises(ValueError, match="kind"):
            _ = dk.PipelineDescriptor(name="rules", version="1", kinds=kinds)
