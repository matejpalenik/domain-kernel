"""Keep the WS-1 family inventory and representative codec bytes under review."""

from __future__ import annotations

import hashlib
from dataclasses import fields, is_dataclass

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import LargeBinary

from domain_kernel import DatabaseCompatibilityError
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.modeling.domain.snapshots import DecisionRecord
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.codecs.record_fields import RecordFields
from domain_kernel.shared.domain.codecs.record_registry import RECORD_TYPES
from domain_kernel.shared.infrastructure.persistence.record_key import RecordKey
from domain_kernel.shared.infrastructure.persistence.schema_metadata import SchemaMetadata
from domain_kernel.shared.infrastructure.persistence.stored_records import (
    StoredRecords,
    VerifiedPayloads,
)
from domain_kernel.shared.infrastructure.persistence.workspace_format import (
    EXTRA_ROOTS,
    FAMILIES,
    GENERATION,
    RECORD_VERSIONS,
    SQLITE_SCHEMA,
)
from tests.support.repository_root import REPOSITORY_ROOT

_FAMILY_COUNT = 25


def test_nested_field_checks_cover_the_closed_record_registry() -> None:
    for record in (*RECORD_TYPES.values(), *EXTRA_ROOTS):
        assert is_dataclass(record)
        assert RecordFields.checks(record=record).keys() == {field.name for field in fields(record)}


def test_all_persisted_payloads_have_one_version_owner() -> None:
    assert GENERATION == "WS-1"
    assert SQLITE_SCHEMA == "16"
    tables = SchemaMetadata.workspace().tables
    binary = {
        (table.name, field.name)
        for table in tables.values()
        for field in table.columns
        if isinstance(field.type, LargeBinary)
    }
    bindings = {(item.table, item.field) for item in FAMILIES}
    assert bindings == binary | {("dk_audit_effect", "identity")}
    assert len(bindings) == len(FAMILIES) == len(dict(RECORD_VERSIONS)) == _FAMILY_COUNT
    roots = [root for family in FAMILIES for root in family.roots]
    assert len(set(roots)) == len(roots)
    for family in FAMILIES:
        assert family.identity in tables[family.table].columns
        assert family.version == (
            4
            if family.name
            in {
                "review_case",
                "candidate_review",
                "decision",
                "candidate",
                "publication",
                "bundle",
            }
            else 3
            if family.name == "discovery_run"
            else 2
            if family.name
            in {
                "review_receipt",
                "validation_report",
                "source_ingestion",
                "copy_intent",
                "definition",
                "extraction_intent",
                "extraction_result",
            }
            else 1
        )
        assert family.roots


def test_retained_runs_restore_exact_bytes_or_report_an_incompatible_family() -> None:
    path = REPOSITORY_ROOT / "tests/support/persistence/fixtures/discovery_runs.jsonl"
    current, historical = path.read_bytes().splitlines()
    assert hashlib.sha256(current).hexdigest() == (
        "1c737abb734470fde307f4501f2212e4f573f2a078a59572190fb3984574eba6"
    )
    assert hashlib.sha256(historical).hexdigest() == (
        "c2508d4422355f6715a00618e2ec6f2666ac31a1793a1679c1fa36a1c855d9aa"
    )
    run = StoredRecords.decode(content=current, expected=DiscoveryRun)
    assert RecordCodec.encode(value=run) == current
    assert b'"coverage_strategy":"focused"' in historical
    with pytest.raises(DatabaseCompatibilityError) as incompatible:
        _ = StoredRecords.decode(content=historical, expected=DiscoveryRun, identifier="secret")
    assert incompatible.value.record_family == "discovery_run"
    assert incompatible.value.inspection.codec_version == 1
    assert incompatible.value.record_id == "sha256:" + hashlib.sha256(historical).hexdigest()
    assert "secret" not in repr(incompatible.value.inspection)


def test_retained_decisions_reject_unknown_semantics_and_envelopes() -> None:
    data = (REPOSITORY_ROOT / "tests/support/persistence/fixtures/decisions.jsonl").read_bytes()
    assert hashlib.sha256(data).hexdigest() == (
        "732b8376eaf314c7782ab6e55b73a50ef7fc1868766a483926f463c1799735b3"
    )
    current, unknown_field, future_version = data.splitlines()
    decision = StoredRecords.decode(content=current, expected=DecisionRecord)
    assert RecordCodec.encode(value=decision) == current
    for payload, version in ((unknown_field, 1), (future_version, 89)):
        with pytest.raises(DatabaseCompatibilityError) as incompatible:
            _ = StoredRecords.decode(content=payload, expected=DecisionRecord)
        assert incompatible.value.record_family == "decision"
        assert incompatible.value.inspection.codec_version == version


@pytest.mark.parametrize(
    ("original", "replacement"),
    [
        (b'"record":"ReviewCaseId"', b'"record":"DecisionId"'),
        (b'"case_version":1', b'"case_version":true'),
        (b'"proposal_ids":[]', b'"proposal_ids":[null]'),
        (b'"supersedes_decision_id":null', b'"supersedes_decision_id":"untyped"'),
        (
            b'{"fields":{"kind":"accept","reason":"Approve."},"record":"Accept"}',
            b'{"fields":{"value":"other"},"record":"DecisionId"}',
        ),
    ],
    ids=["wrong-id-type", "bool-version", "null-item", "bare-id", "unrelated-action"],
)
def test_registered_values_must_match_their_declared_decision_fields(
    original: bytes, replacement: bytes
) -> None:
    data = (REPOSITORY_ROOT / "tests/support/persistence/fixtures/decisions.jsonl").read_bytes()
    current = data.splitlines()[0]
    assert current.count(original) == 1
    content = current.replace(original, replacement)

    with pytest.raises(DatabaseCompatibilityError) as incompatible:
        _ = StoredRecords.decode(content=content, expected=DecisionRecord)
    assert incompatible.value.record_family == "decision"
    assert incompatible.value.inspection.codec_version == 1


@given(st.lists(st.integers(min_value=0, max_value=31), min_size=1, max_size=12))
def test_warm_decision_checks_are_bound_to_every_coordinate(changes: list[int]) -> None:
    """Only the recorded scope, case, version and decision may reuse these bytes."""
    path = REPOSITORY_ROOT / "tests/support/persistence/fixtures/decisions.jsonl"
    content = path.read_bytes().splitlines()[0]
    value = RecordCodec.decode(content=content, expected=DecisionRecord)
    family = next(item for item in FAMILIES if item.name == "decision")
    verified = VerifiedPayloads()
    for change in (0, *changes, 0):
        key = RecordKey(
            project_id=value.scope.project_id.value + ("x" if change & 1 else ""),
            model_id=value.scope.model_id.value + ("x" if change & 2 else ""),
            identifier=value.id.value + ("x" if change & 4 else ""),
            related_id=value.case_id.value + ("x" if change & 8 else ""),
            version=value.case_version + (1 if change & 16 else 0),
        )
        if change:
            with pytest.raises(ValueError, match="does not belong"):
                _ = verified.validate(family=family, content=content, row_key=key)
        else:
            _ = verified.validate(family=family, content=content, row_key=key)
