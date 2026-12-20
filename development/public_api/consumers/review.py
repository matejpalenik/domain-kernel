"""Use each decision selector from an installed SDK."""

import asyncio
from typing import assert_type

import domain_kernel as dk


async def decide() -> None:
    """Inspect an edit and compare the replay against a direct decision."""
    project = await dk.Client().create_project(actor="editor", name="decisions")
    model: dk.Model = await project.create_model(
        actor="editor", name="fees", kind=dk.ModelKind.PROPOSED, description="Fees."
    )
    case = await model.propose_definition(
        actor="editor",
        name="charge",
        meaning="Provisional.",
        body=dk.ConceptDefinition(),
        reason="Inspect charge.",
    )
    edit = dk.EditDefinition(
        target=case.definitions[0], meaning="Excludes tax.", reason="Limit the meaning."
    )
    preview = await model.preview_decision(case=case, decision=edit)
    _ = assert_type(preview, dk.ReviewImpact)
    receipt = await model.record_decision(
        preview=preview, actor="expert", idempotency_key="correct"
    )
    _ = assert_type(receipt, dk.ReviewReceipt)
    replay = await model.record_decision(
        case=case, decision=edit, actor="expert", idempotency_key="correct"
    )
    if receipt != replay or (await model.get_concept(name="charge")).meaning != "Excludes tax.":
        raise RuntimeError("The recorded edit changed on replay.")
    other = await model.propose_definition(
        actor="editor",
        name="surcharge",
        meaning="Unverified.",
        body=dk.ConceptDefinition(),
        reason="Check fee.",
    )
    _ = await model.record_decision(
        case=other, decision=dk.RejectChanges(reason="Unsupported."), actor="expert"
    )


if __name__ == "__main__":
    asyncio.run(decide())
