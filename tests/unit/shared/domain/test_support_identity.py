"""Separate semantic identity from scoped revision and decision identity."""

from dataclasses import replace

import pytest

import domain_kernel as dk
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from tests.support.modeling.attribution import AUTHOR, approved, decision_body, evidence, witnesses


def test_reorder_only_unordered_items_and_refuse_changed_evidence() -> None:
    first, second, third = (evidence(name) for name in ("terms", "limits", "contract"))
    proposed = dk.ProposedSupport(
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED),
        evidence=(witnesses(first, second), witnesses(third, selected=False)),
    )
    original = approved(dk.ConceptDefinition(), proposed, citations=(first, second, third))
    assert original.support is not None
    reordered = replace(
        original,
        evidence=(third, second, first),
        support=replace(
            original.support, evidence=(witnesses(third, selected=False), witnesses(second, first))
        ),
    )
    assert reordered.support is not None
    assert reordered.evidence != original.evidence
    assert reordered.support.content_digest == original.support.content_digest
    with pytest.raises(ValueError, match="stale_support_digest"):
        _ = replace(
            original,
            support=replace(
                original.support,
                evidence=(witnesses(first, second, selected=False), witnesses(third)),
            ),
        )
    with pytest.raises(ValueError, match="stale_support_binding"):
        _ = replace(original, id=dk.DefinitionId(value="other"))
    with pytest.raises(ValueError, match="stale_support_binding"):
        _ = replace(original, decision_ids=(dk.DecisionId(value="old"),))


def test_changed_rule_with_stable_identity_invalidates_a_selector() -> None:
    body = decision_body()
    rule = body.rules[0]
    target = dk.AttributionSelector.select(body=body, part=dk.AttributionPart.RULE, key=rule.id)
    value = approved(
        body,
        dk.ProposedSupport(
            origin=AUTHOR,
            exceptions=(
                dk.AttributionException(selector=target, origin=replace(AUTHOR, actor="team")),
            ),
        ),
    )
    reverse = replace(rule, condition_ids=tuple(reversed(rule.condition_ids)))
    assert replace(value, body=replace(body, rules=(reverse,))).support == value.support
    changed = replace(rule, output_values=(("tax", dk.DecisionValue(value=True)),))
    with pytest.raises(ValueError, match="stale_support_target"):
        _ = replace(value, body=replace(body, rules=(changed,)))


def test_tampering_is_rejected_on_exact_codec_restore() -> None:
    value = approved(dk.ConceptDefinition(), dk.ProposedSupport(origin=AUTHOR))
    assert value.support is not None
    approval = value.support.decisions[0]
    with pytest.raises(ValueError, match="stale_support_binding"):
        _ = replace(value.support, revision=2)
    with pytest.raises(ValueError, match="stale_support_binding"):
        _ = replace(value.support, decisions=(replace(approval, actor="someone else"),))
    raw = RecordCodec.encode(value=value)
    changed = raw.replace(b"Domestic freight", b"Foreign freight")
    assert changed != raw
    with pytest.raises(ValueError, match="stale_support_digest"):
        _ = RecordCodec.decode(content=changed, expected=dk.Definition)
