"""Compare traversal with an independent fixed point over bounded graphs."""

from dataclasses import replace
from datetime import UTC, datetime

from hypothesis import given
from hypothesis import strategies as st

import domain_kernel as dk
from domain_kernel.review.domain.occurrences import alignments_at_revision
from domain_kernel.review.domain.scope import DependencyClosure
from tests.support.modeling.machine_definition import make_machine_definition


@given(
    edges=st.lists(st.tuples(st.integers(0, 7), st.integers(0, 7)), min_size=1, max_size=8),
    roots=st.sets(st.integers(0, 7), min_size=1),
)
def test_retained_closure_is_exact_for_shared_missing_and_cyclic_references(
    edges: list[tuple[int, int]], roots: set[int]
) -> None:
    base = make_machine_definition()
    ids = tuple(dk.DefinitionId(value=f"node-{index}") for index in range(8))
    inventory = tuple(
        replace(
            base,
            id=ids[index],
            name=f"node-{index}",
            body=dk.RelationshipDefinition(
                source_concept_id=ids[left],
                target_concept_id=ids[right],
                cardinality=dk.RelationshipCardinality.many_to_many(),
            ),
        )
        for index, (left, right) in enumerate(edges)
    )
    selected = roots.intersection(range(len(edges)))
    expected = set(selected)
    for _ in edges:
        expected |= {child for parent in expected for child in edges[parent] if child < len(edges)}
    changes = tuple(replace(inventory[index], revision=2) for index in sorted(selected))
    actual = DependencyClosure.reachable(roots=changes, active=inventory)
    assert len(actual) == len(expected)
    assert {(item.id, item.revision) for item in actual} == {
        (ids[index], 2 if index in selected else 1) for index in expected
    }


@given(
    steps=st.lists(
        st.tuples(st.integers(0, 2), st.sampled_from(("map", "exclude", "revise", "reject"))),
        min_size=1,
        max_size=14,
    )
)
def test_only_current_occurrences_authorize_the_inspected_revision(
    steps: list[tuple[int, str]],
) -> None:
    """Compare supersession with the last successful choice for each occurrence."""
    target = replace(make_machine_definition(), status=dk.DefinitionStatus.APPROVED)
    expected: dict[dk.ProposalId, tuple[int | None, dk.DecisionId]] = {}
    records: list[dk.DecisionRecord] = []
    earlier: dict[dk.ProposalId, dk.SourceAlignment] = {}
    for index, (occurrence, choice) in enumerate(steps):
        if choice == "revise":
            target = replace(target, revision=target.revision + 1, meaning=f"Revision {index}.")
            continue
        proposal = dk.ProposalId(value=f"occurrence-{occurrence}")
        identity = dk.DecisionId(value=f"decision-{index}")
        before = earlier.get(proposal)
        effects: tuple[dk.SourceAlignmentChange, ...] = ()
        action: dk.MapToDefinition | dk.Exclude | dk.RejectChanges
        if choice == "reject":
            action = dk.RejectChanges(reason="Keep the existing decision.")
        else:
            mapped = choice == "map"
            action = (
                dk.MapToDefinition(definition=target, reason="Matches this revision.")
                if mapped
                else dk.Exclude(scope_text="Other use", reason="Outside scope.")
            )
            after = dk.SourceAlignment(
                proposal_id=proposal,
                definition_id=target.id if mapped else None,
                definition_revision=target.revision if mapped else None,
                disposition=dk.SourceDisposition.MAPPED
                if mapped
                else dk.SourceDisposition.EXCLUDED,
                decision_id=identity,
                rationale=action.reason,
                context_fingerprint="observed",
            )
            effects = (dk.SourceAlignmentChange(before=before, after=after),)
            earlier[proposal] = after
            expected[proposal] = (target.revision if mapped else None, identity)
        records.append(
            dk.DecisionRecord(
                id=identity,
                scope=target.scope,
                case_id=dk.ReviewCaseId(value=f"case-{index}"),
                case_version=1,
                actor="reviewer",
                recorded_at=datetime(2026, 1, 1, tzinfo=UTC),
                action=action,
                proposal_ids=(proposal,),
                supersedes_decision_id=before.decision_id if before and effects else None,
                applied_changes=dk.ChangeSet(
                    scope=target.scope,
                    changes=(),
                    comparison=dk.ComparisonKind.PROPOSAL,
                    compatibility=dk.Compatibility.COMPATIBLE,
                    source_alignment_changes=effects,
                ),
            )
        )
    actual = alignments_at_revision(decisions=records[::-1], definitions=(target,))
    assert {item.proposal_id: (item.decision_id, item.disposition) for item in actual} == {
        key: (
            identity,
            dk.SourceDisposition.EXCLUDED
            if revision is None
            else dk.SourceDisposition.MAPPED
            if revision == target.revision
            else dk.SourceDisposition.STALE,
        )
        for key, (revision, identity) in expected.items()
    }
