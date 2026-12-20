"""Publish under explicit host authorization using only installed public types."""

import asyncio
from datetime import UTC, datetime
from typing import assert_type

import domain_kernel as dk


async def authorize(*, model: dk.Model, host: dk.PublicationAuthority) -> bytes:
    """Bind a single host assertion and check the version inventory."""
    prepared = await model.prepare_publication()
    _ = assert_type(prepared, dk.PreparedPublication)
    digest = prepared.preparation_hash
    if digest is None:
        raise RuntimeError("No inspected preparation")
    grant = dk.PublicationAuthorization(
        id="warehouse-approval",
        revision=1,
        actor="warehouse:owner",
        scope=model.scope,
        preparation_hash=digest,
        version="June",
        policy_revision=prepared.policy_revision,
    )
    await host.register(approval=grant)
    release = await model.publish(
        publication=prepared, version="June", approval=grant, reason="Issue the agreed definition."
    )
    versions = await model.list_versions()
    _ = assert_type(versions, dk.Page[dk.ModelVersion])
    if versions.items != (release.model_version,) or release.preparation_hash != digest:
        raise RuntimeError("Unexpected authorized release")
    return (await model.get_version(version=release.version)).serialize()


def detached(payload: bytes) -> None:
    """Read the exact reviewed support in the distributed format."""
    bundle: dk.DomainModelBundle = dk.DomainModelBundle.deserialize(payload=payload)
    if bundle.get_definition(name="shipment").support is None or bundle.version != "June":
        raise RuntimeError("Missing release support")


async def main() -> None:
    """Exercise the host configuration without adapters."""
    config = dk.ClientConfiguration(
        authorization=dk.AuthorizationPolicy(
            require_explicit_actor=True, require_publication_authorization=True
        )
    )
    client = dk.Client(actor="warehouse:owner", config=config)
    project = await client.create_project(name="shipping")
    model = await project.create_model(
        name="dispatch", kind=dk.ModelKind.OBSERVED, description="Dispatch practice."
    )
    case = await model.propose_definition(
        name="shipment",
        meaning="An outgoing delivery.",
        body=dk.ConceptDefinition(),
        reason="Record dispatch practice.",
        support=dk.ProposedSupport(
            origin=dk.AuthoredOrigin(
                actor=client.actor, at=datetime.now(UTC), intent=True, reason="Specify shipment."
            )
        ),
    )
    _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason="Verified."))
    detached(await authorize(model=model, host=dk.PublicationAuthority(config=config)))


if __name__ == "__main__":
    asyncio.run(main())
