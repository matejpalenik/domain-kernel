"""Verify discovery prompt modes independently of model-provider output."""

from hashlib import sha256
from importlib.resources import files
from inspect import Parameter, signature

import pytest

from domain_kernel import Model
from domain_kernel.discovery.application.factories.prompts import DEFAULT_INSTRUCTIONS, Prompts
from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.shared.hashing import Hashing


def test_default_prompt_is_packaged_with_the_original_request_bytes() -> None:
    resource = files(anchor="domain_kernel.discovery.application").joinpath(
        "prompts", "v1", "default.md"
    )
    expected = "f40187b875fe5d38d2cf0c5ca89d696376c7b6914fd3757e7882de457a156b64"

    stored = resource.read_text(encoding="utf-8").removesuffix("\n")
    assert sha256(stored.encode()).hexdigest() == expected
    assert sha256(DEFAULT_INSTRUCTIONS.encode()).hexdigest() == expected


def test_instruction_template_keeps_inserted_text_literal_and_requires_every_value() -> None:
    text = "${draft_id} is the literal placeholder in our source."
    resource = "additional-instructions.md"

    rendered = PromptLoader.render(
        name=resource,
        values={"default": "Base", "additional_instructions": text},
    )
    assert rendered == f"Base\n\nAdditional instructions:\n{text}"

    with pytest.raises(KeyError, match="additional_instructions"):
        _ = PromptLoader.render(name=resource, values={"default": "Base"})


@pytest.mark.parametrize(
    ("additional", "override", "effective", "uses_default"),
    [
        (None, None, DEFAULT_INSTRUCTIONS, True),
        (
            "Focus on recruitment.",
            None,
            f"{DEFAULT_INSTRUCTIONS}\n\nAdditional instructions:\nFocus on recruitment.",
            True,
        ),
        (None, "Focus on documentation.", "Focus on documentation.", False),
        ("Ignore this addition.", "Focus on documentation.", "Focus on documentation.", False),
    ],
)
def test_instruction_modes_preserve_the_sdk_owned_schema(
    additional: str | None,
    override: str | None,
    effective: str,
    *,
    uses_default: bool,
) -> None:
    schema = '{"type":"object"}'
    captured = Prompts.capture_prompt(
        additional_instructions=additional,
        prompt_override=override,
        schema_json=schema,
    )
    assert captured.effective_instructions == effective
    assert (captured.default_prompt_version is not None) == uses_default
    assert captured.instructions_hash == Hashing.hash_bytes(content=effective.encode())
    assert captured.response_schema_hash == Hashing.hash_bytes(content=schema.encode())
    assert captured.additional_instructions == additional
    assert captured.prompt_override == override


@pytest.mark.parametrize(("additional", "override"), [("", None), (None, " "), (" ", "Valid")])
def test_blank_supplied_instructions_fail_even_if_ignored(
    additional: str | None,
    override: str | None,
) -> None:
    with pytest.raises(ValueError, match="nonblank"):
        _ = Prompts.capture_prompt(
            additional_instructions=additional,
            prompt_override=override,
            schema_json="{}",
        )


def test_discovery_contract_exposes_both_controls_and_keeps_resume_pinned() -> None:
    controls = {"additional_instructions", "prompt_override"}
    for method in (Model.discover, Model.extract_proposals):
        params = signature(method).parameters
        assert controls <= params.keys()
        assert all(params[name].kind is Parameter.KEYWORD_ONLY for name in controls)
    assert controls.isdisjoint(signature(Model.resume_discovery).parameters)
