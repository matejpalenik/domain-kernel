"""Exercise the closed, provider-free DK1-008 boundary and exact byte limits."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import TypeAdapter

import domain_kernel as dk
from domain_kernel.modeling.application.portable.bundle import (
    DomainModelBundle,
    require_valid_bundle,
    validate_bundle,
)
from tests.integration.modeling.fixtures.wire2.reference import (
    Row,
    checksum,
    definition,
    encode,
    member,
    release,
)
from tests.support.repository_root import REPOSITORY_ROOT

if TYPE_CHECKING:
    from collections.abc import Callable

_FILES = REPOSITORY_ROOT / "tests/integration/modeling/fixtures/wire2"
_AUTHORED = (_FILES / "authored.json").read_bytes()
_CONNECTED = (_FILES / "connected.json").read_bytes()
_LIMIT = 64 * 1024 * 1024
_HEADER = b'{"format":"domain-kernel.bundle","schema_version":"2.0",'


def _read(payload: bytes) -> DomainModelBundle:
    return DomainModelBundle.deserialize(
        payload=payload, expected_payload_hash=dk.ContentHash(checksum(payload))
    )


def _refuse(raw: bytes, code: str) -> None:
    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = _read(raw)
    assert caught.value.issues[0].code == code


@pytest.mark.parametrize("version", ["1.0", "0.1", "3.0", "2.1", "future"])
def test_version_precedes_domain_interpretation(version: str) -> None:
    with pytest.raises(dk.UnsupportedBundleVersionError):
        _ = _read(
            encode(
                {
                    "format": "domain-kernel.bundle",
                    "schema_version": version,
                    "publication": "invalid",
                }
            )
        )
    with pytest.raises(dk.UnsupportedBundleVersionError):
        _ = DomainModelBundle.get_json_schema(schema_version=version)


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b"{}", "bundle_format"),
        (b'{"format":"other","schema_version":"2.0"}', "bundle_format"),
        (b'{"format":"domain-kernel.bundle","schema_version":2}', "bundle_format"),
        (b"[]", "bundle_format"),
        (_HEADER + b'"format":"domain-kernel.bundle"}', "bundle_json"),
        (_HEADER + b'"outer":{"nested":0,"nested":1}}', "bundle_json"),
        (_HEADER + b'"unknown":"domain_kernel.sources"}', "bundle_shape"),
        (_AUTHORED.replace(b'"revision":1', b'"revision":true', 1), "bundle_shape"),
        (_AUTHORED.replace(b'"kind":"concept"', b'"kind":"builtins.eval"'), "bundle_shape"),
        (_AUTHORED.replace(b'"body":', b'"private":null,"body":'), "bundle_shape"),
        (
            _AUTHORED.replace(
                b'"semantic_mapping_version":"1.0"', b'"semantic_mapping_version":"2.0"'
            ),
            "bundle_shape",
        ),
        (_AUTHORED.replace(b'"Product"', rb'"\ud800"'), "bundle_shape"),
        (b"\xff", "bundle_json"),
    ],
)
def test_closed_shape(raw: bytes, code: str) -> None:
    _refuse(raw, code)


@pytest.mark.parametrize(
    "number", [b"NaN", b"Infinity", b"-Infinity", b"1e5000", b"1.0", b"00", b"9" * 4500]
)
def test_invalid_numbers(number: bytes) -> None:
    _refuse(_HEADER + b'"value":' + number + b"}", "bundle_json")


def test_exact_byte_limit_and_digest() -> None:
    padded = _AUTHORED.ljust(_LIMIT)
    assert _read(padded).serialize() == _AUTHORED
    _refuse(padded + b" ", "bundle_size")
    multibyte = _AUTHORED.replace(b"Shop model", "Café".encode())
    with pytest.raises(dk.InvalidBundleError) as caught:
        _ = DomainModelBundle.deserialize(payload=multibyte.decode(), max_bytes=len(multibyte) - 1)
    assert caught.value.issues[0].code == "bundle_size"
    assert (
        DomainModelBundle.deserialize(payload=_AUTHORED, max_bytes=len(_AUTHORED)).serialize()
        == _AUTHORED
    )
    with pytest.raises(ValueError, match="positive integer"):
        _ = DomainModelBundle.deserialize(payload=_AUTHORED, max_bytes=0)


@pytest.mark.parametrize(("depth", "code"), [(96, "bundle_shape"), (97, "bundle_depth")])
def test_depth_boundary_excludes_header_object(depth: int, code: str) -> None:
    _refuse(_HEADER + b'"field":' + b"[" * (depth - 1) + b"0" + b"]" * (depth - 1) + b"}", code)


def test_transport_identity_uses_received_bytes() -> None:
    trusted = dk.ContentHash(checksum(_AUTHORED))
    bundle = _read(_AUTHORED)
    for payload, bad in (
        (_AUTHORED + b" ", trusted),
        (_AUTHORED, bundle.content_hash),
        (_AUTHORED, bundle.publication.candidate.content_hash),
        (_AUTHORED.replace(b"Product", b"product", 1), trusted),
    ):
        with pytest.raises(dk.InvalidBundleError) as caught:
            _ = DomainModelBundle.deserialize(payload=payload, expected_payload_hash=bad)
        assert caught.value.issues[0].code == "transport_hash"
    assert _read(_AUTHORED + b" ").serialize() == _AUTHORED
    assert DomainModelBundle.deserialize(payload=_AUTHORED, expected_payload_hash=trusted) == bundle


def test_replaced_object_must_be_verified_again() -> None:
    bundle = _read(_AUTHORED)
    broken = replace(bundle, content_hash=bundle.publication.candidate.content_hash)
    validation = validate_bundle(bundle=broken)
    assert not validation.valid
    assert validation.issues[0].code == "bundle_hash"
    with pytest.raises(dk.InvalidBundleError):
        require_valid_bundle(bundle=broken)
    with pytest.raises(dk.InvalidBundleError):
        _ = broken.serialize()
    assert _read(bundle.serialize()) == bundle


def test_equivalent_in_memory_order_preserves_cursor_positions() -> None:
    bundle = _read(_CONNECTED)
    page = bundle.list_relationships(limit=1)
    assert page.next_cursor is not None
    pub = bundle.publication
    candidate = pub.candidate
    content = replace(candidate.content, definitions=candidate.content.definitions[::-1])
    reordered = replace(
        bundle, publication=replace(pub, candidate=replace(candidate, content=content))
    )

    assert validate_bundle(bundle=reordered).valid
    assert reordered.serialize() == _CONNECTED
    rest = reordered.list_relationships(cursor=page.next_cursor)
    assert (*page.items, *rest.items) == bundle.relationships
    assert reordered.content == bundle.content


@given(order=st.permutations(range(8)), reverse=st.booleans())
@settings(max_examples=12, deadline=None)
def test_unordered_inventories_recanonicalize(*, order: list[int], reverse: bool) -> None:
    doc = TypeAdapter(Row).validate_json(_CONNECTED)
    candidate = member(member(doc, "publication"), "candidate")
    content = member(candidate, "content")
    items = TypeAdapter(list[Row]).validate_python(content["definitions"])
    content["definitions"] = [items[i] for i in order]
    if reverse:
        candidate["decision_summaries"] = TypeAdapter(list[Row]).validate_python(
            candidate["decision_summaries"]
        )[::-1]
    assert _read(encode(doc)).serialize() == _CONNECTED


@given(st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=30))
@settings(max_examples=15, deadline=None)
def test_unknown_fields_refused_independently_of_value(value: str) -> None:
    _refuse(_AUTHORED[:-1] + b',"extra":' + encode(value) + b"}", "bundle_shape")


def test_distinct_nested_limit_and_version_checks() -> None:
    doc = release("child", [definition("item", "child")])
    for i in range(16):
        model = f"m{i}"
        doc = release(model, [definition("item", model)], children=(doc,))
    raw = encode(doc)
    assert _read(raw).serialize() == raw
    _refuse(
        encode(release("root", [definition("item", "root")], children=(doc,))), "dependency_depth"
    )
    with pytest.raises(dk.UnsupportedBundleVersionError):
        _ = _read(_CONNECTED.replace(b'"schema_version":"2.0"', b'"schema_version":"1.0"', 1))


def test_schema_and_fixed_inputs() -> None:
    schema = DomainModelBundle.get_json_schema(schema_version="2.0")
    assert '"additionalProperties":false' in schema
    assert "applied_changes" not in schema
    assert "DecisionRecord" not in schema
    _ = subprocess.run(  # noqa: S603 - Fixed independent validator and local test fixtures.
        [sys.executable, "-I", "-c", _CHECK_SCHEMA], cwd=_FILES, input=schema, text=True, check=True
    )


_CHECK_SCHEMA = """
import json
import sys
from pathlib import Path
from jsonschema import Draft202012Validator

schema = json.load(sys.stdin)
Draft202012Validator.check_schema(schema)
validator = Draft202012Validator(schema)
for name in ("authored", "charges", "connected"):
    validator.validate(json.loads(Path(name + ".json").read_bytes()))
"""


def test_caller_cannot_increase_the_archive_limit() -> None:
    with pytest.raises(dk.InvalidBundleError) as oversized:
        _ = DomainModelBundle.deserialize(payload=_AUTHORED.ljust(_LIMIT + 1), max_bytes=_LIMIT + 1)
    assert oversized.value.issues[0].code == "bundle_size"


def test_invalid_runtime_selector_combinations() -> None:
    bundle = _read(_CONNECTED)
    customer = bundle.get_concept(name="customer")

    def invoke(operation: Callable[..., object], **kwargs: object) -> None:
        _ = operation(**kwargs)

    with pytest.raises(TypeError):
        invoke(bundle.get_definition, definition_id=dk.ModelId(customer.id.value))
    with pytest.raises(ValueError, match="exactly one"):
        invoke(bundle.get_definition)
    with pytest.raises(ValueError, match="exactly one"):
        invoke(bundle.get_concept, name=customer.name, concept_id=customer.id)
    with pytest.raises(ValueError, match="directional"):
        invoke(bundle.list_relationships, concept=customer, source=customer)
    with pytest.raises(TypeError):
        invoke(bundle.list_relationships, target=customer.id)
    with pytest.raises(TypeError):
        invoke(DomainModelBundle.deserialize, payload=_CONNECTED, expected_hash=bundle.content_hash)
    with pytest.raises(ValueError, match="positive integer"):
        _ = bundle.list_relationships(limit=True)
