"""The website reference describes delivered symbols and their actual source."""

import re
import subprocess
import sys

import pytest

import domain_kernel
from development.docs import reference
from development.public_api.manifest import Contract
from tests.support.repository_root import REPOSITORY_ROOT


def test_reference_covers_only_implemented_public_exports() -> None:
    result = reference(root=REPOSITORY_ROOT)
    assert {item.name for item in result.symbols} == set(domain_kernel.__all__)
    assert "DomainKernelClient" not in {item.name for item in result.symbols}


def test_reference_covers_each_primary_journey_and_its_guidance() -> None:
    contract = Contract.load(root=REPOSITORY_ROOT)
    symbols = reference(root=REPOSITORY_ROOT).symbols

    primary = [
        (entry.name, entry.lifecycle, entry.errors)
        for symbol in symbols
        for entry in (symbol, *symbol.methods)
        if entry.route == "primary"
    ]

    assert sorted(primary) == sorted(
        (journey.primary, journey.lifecycle, journey.errors)
        for journey in contract.journeys.values()
    )


def test_reference_includes_error_details_without_initializer_expressions() -> None:
    symbols = {item.name: item for item in reference(root=REPOSITORY_ROOT).symbols}

    for name, field, annotation in (
        ("InferenceError", "issue", "Issue | None"),
        ("InvalidDecisionError", "issues", "tuple[Issue, ...]"),
        ("ProjectionBlockedError", "assessment", "ProjectionAssessment"),
    ):
        fields = {item.name: item for item in symbols[name].fields}
        assert fields[field].annotation == annotation
        assert fields[field].default == ""
        assert {"code", "retryable"} <= fields.keys()


def test_reference_preserves_inherited_fields_and_explicit_signatures() -> None:
    symbols = {item.name: item for item in reference(root=REPOSITORY_ROOT).symbols}
    identifier = symbols.get("ProjectId")
    assert identifier is not None
    assert [(field.name, field.annotation) for field in identifier.fields] == [("value", "str")]
    for kind in ("Concept", "Process"):
        fields = {field.name: field.annotation for field in symbols[kind].fields}
        assert fields["body"] == f"{kind}Definition"
        assert fields["id"] == "DefinitionId"
    assert symbols["VersionExistsError"].signature == "VersionExistsError()"
    issue = symbols["Issue"]
    assert "*, code: str" in issue.signature
    assert "path: Sequence[str | int]" in issue.signature
    assert issue.description == "Sanitized diagnostic attached to validation and typed failures."
    assert symbols["Page"].signature.startswith("Page[T](*, items: Sequence[T]")
    assert symbols["reason_ontology"].signature.startswith(
        "async def reason_ontology(*, ontology: OntologyClosure"
    )


def test_reference_retains_enum_values_and_locatable_source() -> None:
    symbols = {item.name: item for item in reference(root=REPOSITORY_ROOT).symbols}
    status = symbols.get("CaseStatus")
    assert status is not None
    assert {member.name for member in status.members} == {
        member.name for member in domain_kernel.CaseStatus
    }
    for item in symbols.values():
        assert (REPOSITORY_ROOT / item.source).is_file()
        assert item.line > 0
        assert item.description


@pytest.mark.parametrize("page", ["quickstart", "reference"])
def test_published_python_examples_execute(page: str) -> None:
    text = (REPOSITORY_ROOT / "apps/docs/src/app" / page / "page.mdx").read_text()
    examples = [
        match.group(1) for match in re.finditer(r"```python\n(.*?)\n```", text, flags=re.DOTALL)
    ]
    assert examples
    for example in examples:
        # These are trusted, repository-owned examples executed in the test interpreter.
        result = subprocess.run(  # noqa: S603 -- fixed interpreter, reviewed source snippets
            [sys.executable, "-c", example],
            cwd=REPOSITORY_ROOT,
            check=True,
            text=True,
            capture_output=True,
        )
        assert result.stdout.strip()


def test_reference_classifies_operations_without_advertising_private_wiring() -> None:
    symbols = {item.name: item for item in reference(root=REPOSITORY_ROOT).symbols}
    assert symbols["Client"].status == "candidate"
    assert symbols["S3ReaderAdapter"].extras == ["s3"]
    assert symbols["S3ReaderAdapter"].status == "experimental"
    assert symbols["Project"].signature == "Project (returned by the SDK)"
    assert "transactions" not in symbols["Model"].signature
    assert "format" in {field.name for field in symbols["PDF"].fields if field.derived}
    assert "format:" not in symbols["PDF"].signature
    operations = {m.name: m for m in symbols["Model"].methods}
    assert {
        "Model.submit_changes",
        "Model.draft_changes",
        "Model.preview_decision",
        "Model.record_decision",
    } <= operations.keys()
    assert "Model.discover_deferred" not in operations
    assert "OwlReasoner" not in symbols
    assert "Client.open_ontology" not in {m.name for m in symbols["Client"].methods}
    for symbol in symbols.values():
        for method in symbol.methods:
            assert not re.search(r"#\d+", method.limitation + method.purpose)
    stream = operations["Model.iter_review_cases"]
    assert stream.route == "advanced"
    assert stream.status == "alpha"
    assert stream.signature.startswith("async-iterate(")
    assert "transaction" in stream.lifecycle
    assert "StaleStateError" in operations["Model.record_decision"].errors
    assert all(
        method.name != "DomainModelBundle.from_approved"
        for method in symbols["DomainModelBundle"].methods
    )
