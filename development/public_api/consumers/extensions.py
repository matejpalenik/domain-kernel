"""Host-defined validation without a persistence or discovery implementation."""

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


def bind() -> dk.Client:
    """Supply an application-owned protocol implementation."""
    validator: dk.SemanticValidator = HostValidator()
    return dk.Client(integrations=dk.ClientIntegrations(validators=(validator,)))


if __name__ == "__main__":
    _ = bind()
    if set(sys.modules).intersection(
        {"sqlite3", "sqlalchemy", "aiosqlite", "psycopg", "litellm", "rdflib", "docling"}
    ):
        raise RuntimeError("Extension resolution imported an adapter runtime")
