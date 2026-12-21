"""Exercise stale authorization after changes in different orders."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

import domain_kernel as dk
from domain_kernel.modeling.domain.publications import require_current_publication
from tests.support.modeling.attribution import AUTHOR

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_changing_any_guard_invalidates_the_preparation(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    project = await dk.Client(actor="author", config=config).create_project(name="delivery")
    model = await project.create_model(
        name="charges", kind=dk.ModelKind.OBSERVED, description="Delivery terms."
    )
    case = await model.propose_definition(
        support=dk.ProposedSupport(origin=AUTHOR),
        name="fee",
        meaning="Shipping fee.",
        body=dk.ConceptDefinition(),
        reason="Check.",
    )
    _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason="Verified."))
    original = await model.prepare_publication()

    @settings(max_examples=150, deadline=timedelta(seconds=5))
    @example(["edit", "policy", "retry", "reset", "retry", "scope"])
    @given(
        st.lists(
            st.sampled_from(
                ("reset", "edit", "support", "scope", "decision", "policy", "foreign", "retry")
            ),
            min_size=1,
            max_size=14,
        )
    )
    def check(actions: list[str]) -> None:
        # Each reset starts from the original inspected snapshot in a new branch of the trace.
        current = original.candidate
        policy = original.policy_fingerprint
        changed: set[str] = set()
        for index, step in enumerate(actions):
            if step == "reset":
                current, policy = original.candidate, original.policy_fingerprint
                changed.clear()
            elif step != "retry":
                changed.add(step)
                if step == "policy":
                    policy += "-revised"
                else:
                    current = _mutate(current, step=step, index=index)
            if changed:
                error = dk.ScopeMismatchError if "foreign" in changed else dk.StaleStateError
                with pytest.raises(error):
                    require_current_publication(
                        publication=original, current=current, policy_fingerprint=policy
                    )
            else:
                require_current_publication(
                    publication=original, current=current, policy_fingerprint=policy
                )

    check()


def _mutate(current: dk.Candidate, *, step: str, index: int) -> dk.Candidate:
    if step == "foreign":
        other = replace(current.scope, model_id=dk.ModelId(value=f"foreign-{index}"))
        return replace(current, scope=other)
    if step == "edit":
        return replace(current, workspace_revision=current.workspace_revision + 1)
    if step == "decision":
        return replace(current, review_snapshot_version=current.review_snapshot_version + 1)
    digest = dk.ContentHash(value="sha256:" + f"{index + 1:064x}")
    if step == "support":
        return replace(current, content_hash=digest)
    return replace(current, review_snapshot_hash=digest)
