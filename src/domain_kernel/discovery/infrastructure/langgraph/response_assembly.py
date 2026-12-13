"""Assemble the checked claims and the durable results of graph execution."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.mappers.endpoint_repair_mapper import EndpointRepairMapper
from domain_kernel.discovery.application.policies.claims import scope_shadow_policy as scope_shadow
from domain_kernel.discovery.application.policies.coverage import (
    focused_omissions_policy as focused_omissions,
)
from domain_kernel.discovery.application.policies.endpoints import (
    continuation_bindings_policy as continuation_bindings,
)
from domain_kernel.discovery.application.policies.endpoints import (
    held_endpoints_policy as held_endpoints,
)
from domain_kernel.discovery.application.policies.evidence import (
    evidence_binding_policy as evidence_binding,
)
from domain_kernel.discovery.application.schemas.claims.bound_claim import BoundClaim
from domain_kernel.discovery.application.schemas.claims.finding import Finding
from domain_kernel.discovery.application.schemas.claims.verified_alias import VerifiedAlias
from domain_kernel.discovery.application.schemas.endpoints.binding_envelope import BindingEnvelope
from domain_kernel.discovery.application.schemas.endpoints.edge_binding import EdgeBinding
from domain_kernel.discovery.application.schemas.endpoints.endpoint_reference import (
    EndpointReference,
)
from domain_kernel.discovery.application.schemas.held.held_claim import HeldClaim
from domain_kernel.discovery.application.schemas.held.held_claims import HeldClaims
from domain_kernel.discovery.application.schemas.held.recovery import Recovery
from domain_kernel.discovery.application.schemas.omissions.window_manifest import WindowManifest
from domain_kernel.discovery.application.state.claim_graph import ClaimGraph
from domain_kernel.discovery.infrastructure.checkpoints import Checkpoints
from domain_kernel.discovery.infrastructure.langgraph.mappers.discovery_response_mapper import (
    DiscoveryResponseMapper,
)
from domain_kernel.discovery.infrastructure.langgraph.stage_helpers import (
    StageHelpers,
)

if TYPE_CHECKING:
    from collections.abc import (
        Mapping,
        Sequence,
    )

    from domain_kernel.discovery.application.results.model_response import ModelResponse
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
    from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.claims.located_mention import LocatedMention
    from domain_kernel.discovery.application.schemas.held.recovered_edge import RecoveredEdge
    from domain_kernel.discovery.infrastructure.langgraph.execution_state import ExecutionState


@final
class ResponseAssembly:
    """Assemble the checked claims and the durable results of graph execution."""

    def __init__(self, *, state: ExecutionState) -> None:
        """Bind the request state and the stages needed for this responsibility."""
        self._state = state

    def fits_held_overlay(self, *, graph: ClaimGraph, recovered: list[RecoveredEdge]) -> bool:
        """Check whether recovered edges fit the captured output and graph limits."""
        limit = self._state.request.discovery_output_bytes
        if limit is None:
            return True

        rows = [claim for claim in graph.claims if claim.claim_id not in self._state.edge_findings]
        names = ClaimGraph.proposal_names(claims=rows)
        held_endpoints.HeldEndpointsPolicy.append_overlay(
            recovery=Recovery(recovered=recovered),
            rows=rows,
            names=names,
            origins={},
        )

        return (
            len(json.dumps(DiscoveryResponseMapper.proposal_rows(rows=rows, names=names)).encode())
            <= limit
        )

    def assemble(self, batches: list[BatchResult]) -> ClaimGraph:
        """Assemble the admitted claim graph from the checked source batches."""
        return ClaimGraph.assemble_claims(
            accepted=(c for batch in batches for c in batch.accepted),
            aliases=self._state.aliases,
            approved_concepts=self._state.approved | self._state.pending_concepts.keys(),
            consolidate_punctuation=self._state.config.targeted_recovery,
        )

    def finish(self, *, batches: list[BatchResult]) -> ModelResponse:
        """Return a provider response and retained diagnostics for the completed graph."""
        graph, rows, pending_holds = self.checked_graph(batches=batches)
        findings = [f for batch in batches for f in batch.findings] + graph.findings
        if self._state.request.discovery_continuation and not self._state.config.binding_contract:
            findings.extend(self._bind_continuation_edges(graph=graph, batches=batches))

        for claim_id, finding in self._state.edge_findings.items():
            findings.extend(
                finding.model_copy(update={"claim_id": origin})
                for origin in graph.origins[claim_id]
            )

        groups = StageHelpers.closed_components(rows)
        if len(groups) > 1:
            findings.append(
                Finding(stage="connectivity", detail=f"Review {len(groups)} separate components.")
            )

        assembled = rows
        if self._state.uses_mention_table:
            rows = evidence_binding.EvidenceBindingPolicy.project_claims(
                rows=rows, approved=self._state.approved
            )

        names = ClaimGraph.proposal_names(claims=rows)
        if self._state.held_recovery.recovered:
            held_endpoints.HeldEndpointsPolicy.append_overlay(
                recovery=self._state.held_recovery, rows=rows, names=names, origins=graph.origins
            )

        for follow_up in self._state.focused_omissions:
            focused_omissions.FocusedOmissionsPolicy.append(
                rows=rows, names=names, origins=graph.origins, additions=follow_up.additions
            )

        return self._finish_output(
            batches=batches,
            graph=graph,
            rows=rows,
            names=names,
            assembled=assembled,
            groups=groups,
            findings=findings,
            pending_holds=pending_holds,
        )

    def _bind_continuation_edges(
        self, *, graph: ClaimGraph, batches: Sequence[BatchResult]
    ) -> list[Finding]:
        """Recover exact endpoint bindings from the original continuation evidence."""
        held = held_endpoints.HeldEndpointsPolicy.assembly_holds(graph=graph, batches=batches)
        prior = self._state.held_recovery.recovered
        resolved = {item.edge.claim_id for item in prior}
        for claim_id in resolved:
            _ = held.pop(claim_id, None)

        additions = continuation_bindings.ContinuationBindingsPolicy.recover(
            graph=graph,
            held=list(held.values()),
            inputs=self._state.request.inputs,
            reserved=self._state.approved
            | self._state.pending_concepts.keys()
            | {concept.name for item in prior for concept in item.concepts},
        )
        if additions and not self.fits_held_overlay(graph=graph, recovered=[*prior, *additions]):
            additions = []

        held.update({item.claim.claim_id: item for item in self._state.held_recovery.held})
        resolved.update(item.edge.claim_id for item in additions)
        self._state.held_recovery = Recovery(
            held=[item for key, item in held.items() if key not in resolved],
            recovered=[*prior, *additions],
        )

        return [
            Finding(
                stage="binding",
                claim_id=item.edge.claim_id,
                name=item.edge.name,
                detail="Bound the verified assertion to exact participants in its sentence.",
            )
            for item in additions
        ]

    def checked_graph(
        self, *, batches: list[BatchResult]
    ) -> tuple[ClaimGraph, list[IdentifiedClaim], dict[str, HeldClaim]]:
        """Apply edge verification and retained recovery to the assembled graph."""
        graph = self.assemble(batches)
        ClaimGraph.include_verified_evidence(graph=graph, batches=batches)
        rows = [c for c in graph.claims if c.claim_id not in self._state.edge_findings]
        pending_holds = self._pending_endpoint_holds(rows=rows)
        rows = [claim for claim in rows if claim.claim_id not in pending_holds]
        for row in rows:
            for witness in self._state.endpoint_evidence.get(row.claim_id, ()):
                if witness not in row.evidence:
                    row.evidence.append(witness)

        return graph, rows, pending_holds

    def _finish_output(  # noqa: PLR0913 - Render the exact assembled and checked projection.
        self,
        *,
        batches: list[BatchResult],
        graph: ClaimGraph,
        rows: list[IdentifiedClaim],
        names: dict[str, str],
        assembled: list[IdentifiedClaim],
        groups: list[list[str]],
        findings: list[Finding],
        pending_holds: dict[str, HeldClaim],
    ) -> ModelResponse:
        """Encode the accepted proposals and their exact binding and coverage receipts."""
        binding = (
            self._binding_output(
                batches=batches,
                graph=graph,
                assembled=assembled,
                names=names,
            ).model_dump_json()
            if self._state.stable_binding
            else None
        )
        if self._state.repair_index is not None:
            repair = EndpointRepairMapper.project(
                graph=graph,
                accepted_rows=assembled,
                batches=batches,
                names=names,
                index=self._state.repair_index,
                aliases={
                    name: alias
                    for name, alias in self._state.aliases.items()
                    if isinstance(alias, VerifiedAlias)
                },
            )
            rows = repair.rows
            binding = repair.binding.model_dump_json()
            findings.extend(
                Finding(stage="binding", claim_id=edge.claim_id, detail=edge.reason)
                for edge in repair.binding.edges
                if edge.reason is not None
            )

        rows, names = self._stage_pending_relationships(rows=rows, names=names, holds=pending_holds)
        output = DiscoveryResponseMapper.proposal_rows(rows=rows, names=names)
        projection = {
            origin: names[c.claim_id] for c in rows for origin in graph.origins[c.claim_id]
        }
        self._report(
            batches=batches, rows=rows, groups=groups, findings=findings, projection=projection
        )
        coverage = (
            WindowManifest(windows=self._state.omission_windows)
            if self._state.config.resumable_omissions
            else None
        )
        held = (
            HeldClaims(
                held=[
                    *self._state.held_recovery.held,
                    *(
                        item.model_copy(update={"proposal_name": names.get(key)})
                        if item.proposal_name is not None
                        else item
                        for key, item in pending_holds.items()
                    ),
                ]
            )
            if self._state.held_recovery.held or pending_holds
            else None
        )
        return DiscoveryResponseMapper.from_graph(
            output=output,
            binding=binding,
            receipts=self._state.receipts,
            coverage=coverage,
            held=held,
        )

    def _stage_pending_relationships(
        self,
        *,
        rows: list[IdentifiedClaim],
        names: dict[str, str],
        holds: dict[str, HeldClaim],
    ) -> tuple[list[IdentifiedClaim], dict[str, str]]:
        """Capture relationships that still need an exact endpoint decision."""
        candidates = [
            item.claim
            for item in holds.values()
            if item.proposal_name is not None and item.claim.claim_id not in names
        ]
        if not candidates:
            return rows, names

        staged_rows, staged_names = list(rows), dict(names)
        held_endpoints.HeldEndpointsPolicy.append_relationships(
            edges=candidates, rows=staged_rows, names=staged_names
        )
        limit = self._state.request.discovery_output_bytes
        if (
            limit is not None
            and len(
                json.dumps(
                    DiscoveryResponseMapper.proposal_rows(rows=staged_rows, names=staged_names)
                ).encode()
            )
            > limit
        ):
            return rows, names

        return staged_rows, staged_names

    def _pending_endpoint_holds(self, *, rows: Sequence[IdentifiedClaim]) -> dict[str, HeldClaim]:
        """Build the held evidence records for unresolved endpoint occurrences."""
        if not self._state.pending_concepts:
            return {}

        concepts = {c.name: c for c in rows if c.kind == "concept"}
        result: dict[str, HeldClaim] = {}
        for claim in rows:
            endpoints = tuple(name for name in (claim.source, claim.target) if name is not None)
            pending = {
                name: self._state.pending_concepts[name][0]
                for name in endpoints
                if name in self._state.pending_concepts
            }
            if not pending:
                continue

            locally_verified = (
                bool(self._state.request.discovery_continuation)
                and not self._state.config.binding_contract
                and pending.keys() <= concepts.keys()
                and held_endpoints.HeldEndpointsPolicy.cites_local_endpoints(
                    claim=claim,
                    concepts=[concepts[name] for name in endpoints if name in concepts],
                    inputs=self._state.request.inputs,
                )
            )
            result[claim.claim_id] = HeldClaim(
                claim=claim,
                reason="Review the concept proposed in an earlier discovery run.",
                dependency_ids=list(dict.fromkeys(pending.values())),
                proposal_name=claim.name if locally_verified else None,
            )

        return result

    def _binding_output(
        self,
        *,
        batches: list[BatchResult],
        graph: ClaimGraph,
        assembled: list[IdentifiedClaim],
        names: Mapping[str, str],
    ) -> BindingEnvelope:
        """Encode verified endpoint bindings and any retained recovery decisions."""
        edges: list[EdgeBinding] = []
        covered: set[str] = set()
        extracted = {
            claim.claim_id: claim
            for batch in reversed(batches)
            for claim in reversed(batch.candidates)
            if isinstance(claim, BoundClaim) and claim.kind == "relationship"
        }
        for claim in assembled:
            if isinstance(claim, BoundClaim) and claim.kind == "relationship":
                origins = graph.origins[claim.claim_id]
                covered.update(origins)
                edges.append(
                    self._edge_binding(
                        claim=claim,
                        proposal_name=names[claim.claim_id],
                        origins=origins,
                        original=extracted.get(claim.claim_id),
                    )
                )

        candidates = {
            claim.claim_id: claim
            for batch in batches
            for claim in (*batch.candidates, *batch.held, *batch.accepted)
            if isinstance(claim, BoundClaim) and claim.kind == "relationship"
        }
        candidates.update(
            (claim.claim_id, claim)
            for claim in graph.claims
            if isinstance(claim, BoundClaim) and claim.kind == "relationship"
        )
        held_reasons = {
            finding.claim_id: finding.detail
            for finding in (*graph.findings, *self._state.edge_findings.values())
        }
        held_reasons.update(
            (finding.claim_id, finding.detail)
            for batch in batches
            for finding in batch.findings
            if finding.stage == "binding"
        )
        edges.extend(
            self._edge_binding(
                claim=claim,
                proposal_name=None,
                origins=[claim_id],
                reason=held_reasons.get(
                    claim_id, "Review the source support for this relationship."
                ),
                original=extracted.get(claim_id),
            )
            for claim_id, claim in candidates.items()
            if claim_id not in covered
        )
        unresolved = {item.claim_id: item for batch in batches for item in batch.unbound}
        edges.extend(
            EdgeBinding(
                claim_id=item.claim_id,
                proposal_name=None,
                source=None,
                target=None,
                evidence=item.evidence,
                identity_evidence=[],
                origin_claim_ids=[item.claim_id],
                reason=(
                    "At least one participant reference or required source quotation "
                    "could not be located."
                ),
            )
            for item in unresolved.values()
        )

        return BindingEnvelope(
            concepts={
                item.name: names[item.claim_id] for item in assembled if item.kind == "concept"
            },
            edges=edges,
        )

    def _edge_binding(
        self,
        *,
        claim: BoundClaim,
        proposal_name: str | None,
        origins: list[str],
        reason: str | None = None,
        original: BoundClaim | None = None,
    ) -> EdgeBinding:
        """Construct the exact recorded binding for one checked relationship."""
        identity: list[Anchor] = []

        def reference(
            mention: LocatedMention | None,
            key: str | None,
        ) -> EndpointReference | None:
            """Render the exact relationship endpoint reference for the response."""
            if mention is None:
                return None

            if mention.identity_witness is not None:
                identity.append(mention.identity_witness)
            elif isinstance(alias := self._state.aliases.get(mention.id), VerifiedAlias):
                identity.append(alias.identity_witness)

            if key is not None:
                key = self._state.approved_keys.get(key, key)

            return EndpointReference(occurrence=mention, concept_key=key)

        source = reference(claim.subject, claim.source)
        target = reference(claim.object, claim.target)

        return EdgeBinding(
            claim_id=claim.claim_id,
            proposal_name=proposal_name,
            source=source,
            target=target,
            evidence=self._state.endpoint_evidence.get(claim.claim_id, claim.evidence),
            identity_evidence=identity,
            origin_claim_ids=origins,
            reason=reason,
            previous_source=(
                self._prior_endpoint(mention=original.subject, chosen=claim.subject)
                if original is not None
                else None
            ),
            previous_target=(
                self._prior_endpoint(mention=original.object, chosen=claim.object)
                if original is not None
                else None
            ),
        )

    def _prior_endpoint(
        self, *, mention: LocatedMention | None, chosen: LocatedMention | None
    ) -> EndpointReference | None:
        """Restore the exact endpoint reference captured by the prior discovery."""
        if mention is None or mention == chosen:
            return None

        key = mention.endpoint
        return EndpointReference(
            occurrence=mention, concept_key=self._state.approved_keys.get(key, key)
        )

    def _report(
        self,
        *,
        batches: list[BatchResult],
        rows: Sequence[IdentifiedClaim],
        groups: list[list[str]],
        findings: list[Finding],
        projection: Mapping[str, str],
    ) -> None:
        """Write the private staged discovery audit with retained provider and evidence details."""
        report: dict[str, object] = {
            "version": 6
            if self._state.repaired_binding
            else (
                5 if self._state.stable_binding else 4 if self._state.config.binding_contract else 3
            ),
            "proposal_names_by_claim_id": dict(projection),
            "verification": self._state.config.verification,
            "aliases": [a.model_dump() for a in self._state.aliases.values()],
            "profile": self._state.config.profile,
            "batches": [b.model_dump() for b in batches],
            "claims": [c.model_dump() for c in rows],
            "components": groups,
            "findings": [f.model_dump() for f in findings],
            "locators": [
                {
                    "revision": p.evidence[0].source.revision_id.value,
                    "locator": asdict(p.evidence[0].locator),
                    "parser": p.evidence[0].processing.parser_version,
                }
                for p in self._state.request.inputs
            ],
        }
        if self._state.focused_omissions:
            report["focused_omissions"] = [
                result.model_dump() for result in self._state.focused_omissions
            ]

        if self._state.config.scope_shadow:
            report["scope_shadow"] = asdict(
                scope_shadow.ScopeShadowPolicy.inspect(rows=rows, inputs=self._state.request.inputs)
            )

        if self._state.decisions_audit is not None:
            report["endpoint_decisions"] = self._state.decisions_audit.model_dump()

        if self._state.config.stage_routes:
            report["stage_routes"] = {
                stage.value: r.profile for stage, r in self._state.config.stage_routes.items()
            }
            report["receipts"] = [receipt.model_dump() for receipt in self._state.receipts]

        if self._state.config.retain_responses:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", self._state.request.request_id):
                raise InferenceError(message="Use a safe run identifier for the audit report.")

            path = self._state.config.directory / (self._state.request.request_id + ".json")
            if (
                contract := self._state.config.binding_contract
                or self._state.source_identity_policy
            ):
                report["contract"] = contract
                path = (
                    self._state.config.directory
                    / self._state.request.request_id
                    / (self._state.checkpoint_key + ".json")
                )

            Checkpoints.write_private(
                path=path,
                payload=json.dumps(report, ensure_ascii=False, indent=2).encode(),
            )
