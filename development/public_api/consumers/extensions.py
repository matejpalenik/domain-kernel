"""Host-defined validation and reasoning without adapter runtimes."""

import sys

import domain_kernel as dk


class HostValidator:
    """An example of the minimum validator the host can supply."""

    @property
    def fingerprint(self) -> str:
        """Identify the host policy."""
        return "warehouse"

    async def validate(
        self, *, candidate: dk.Candidate, reference_pack: dk.ReferencePack | None
    ) -> dk.ValidationReport:
        """No validation may start during composition."""
        _ = candidate, reference_pack
        raise RuntimeError("Client construction ran a validator")


class HostReasoner:
    """A host can supply reasoning without installing a bundled engine."""

    @property
    def capabilities(self) -> dk.OntologyCapabilities:
        """Report a host identity without claiming any supported tasks."""
        return dk.OntologyCapabilities(adapter_id="warehouse", adapter_version="1")

    async def reason(
        self,
        *,
        ontology: dk.OntologyClosure,
        request: dk.ReasoningRequest,
        limits: dk.OntologyLimits,
    ) -> dk.ReasoningResult:
        """Resolving the host protocol must never execute a reasoning task."""
        _ = ontology, request, limits
        raise RuntimeError("Unexpected reasoning request")


def bind() -> dk.Client:
    """Supply an application-owned protocol implementation."""
    validator: dk.SemanticValidator = HostValidator()
    return dk.Client(integrations=dk.ClientIntegrations(validators=(validator,)))


if __name__ == "__main__":
    _ = bind()
    reasoner: dk.OntologyReasoner = HostReasoner()
    if reasoner.capabilities.adapter_id != "warehouse":
        raise RuntimeError("Unexpected host reasoner identity")
    if set(sys.modules).intersection(
        {"sqlite3", "sqlalchemy", "aiosqlite", "psycopg", "litellm", "rdflib", "docling"}
    ):
        raise RuntimeError("Extension resolution imported an adapter runtime")
