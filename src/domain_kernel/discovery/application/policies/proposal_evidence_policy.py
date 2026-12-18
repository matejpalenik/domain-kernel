"""Resolve strategy witnesses to the common support inventory without granting review authority."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.discovery.domain.value_objects.cell_claim import CellClaim
from domain_kernel.discovery.domain.value_objects.record_claim import RecordClaim
from domain_kernel.discovery.domain.value_objects.text_claim import TextClaim
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.enums.value_set_membership import ValueSetMembership
from domain_kernel.shared.domain.validators.definition_support_validation import check_inventory
from domain_kernel.shared.domain.value_objects.attribution_selector import AttributionPart
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.definition_support import (
    AttributionException,
    EvidenceWitness,
    ProposedSupport,
    WitnessGroup,
    WitnessRole,
)
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.rule_definition import RuleDefinition
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.domain.parsed_codec import cell_value

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
    from domain_kernel.discovery.domain.value_objects.definition_proposal import DefinitionProposal
    from domain_kernel.discovery.domain.value_objects.issued_evidence import IssuedEvidence
    from domain_kernel.discovery.domain.value_objects.proposal_assertion import ProposalAssertion
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
    from domain_kernel.discovery.domain.value_objects.proposal_citation import ProposalCitation
    from domain_kernel.discovery.domain.value_objects.proposal_group import ProposalGroup
    from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.value_objects.attribution_selector import AttributionSelector
    from domain_kernel.sources.domain.models import Evidence


@final
class ProposalEvidencePolicy:
    """Require a complete and exact assignment between declared groups and issued citations."""

    def __init__(
        self,
        *,
        scope: ProposalScope,
        issued: tuple[IssuedEvidence, ...],
        evidence: tuple[Evidence, ...],
    ) -> None:
        """Index only SDK-held correspondence and the corresponding original citations."""
        self._scope = scope
        self._issued = {item.witness_id: item for item in issued}
        self._citations = {item.id: item for item in evidence}
        self._headers = {item.id: item for item in scope.manifest.captures}
        if len(self._issued) != len(issued) or len(self._citations) != len(evidence):
            raise ProposalValidationError(
                issue=Issue(
                    code="duplicate_witness",
                    path=("evidence",),
                    message="Supply one original correspondence per issued witness and citation.",
                )
            )

    def resolve(self, *, index: int, proposal: DefinitionProposal) -> ProposedSupport:
        """Use the same canonical evidence, group and attribution checks as reviewed support."""
        try:
            return self._support(proposal=proposal)
        except (ValueError, TypeError, KeyError) as error:
            reason = str(error) if isinstance(error, ValueError) else ""
            code = (
                reason
                if reason
                in {
                    "unknown_support_target",
                    "stale_support_target",
                    "duplicate_support_target",
                    "overlapping_support_targets",
                    "ambiguous_support_target",
                    "incomplete_witness_group",
                    "unknown_witness",
                    "record_role",
                    "record_join",
                    "observed_restriction",
                    "foreign_run",
                }
                else "invalid_witness_group"
            )
            raise ProposalValidationError(
                issue=Issue(
                    code=code,
                    path=("proposals", index, "support"),
                    message="Check issued groups, selectors and qualifications.",
                )
            ) from None

    def _support(self, *, proposal: DefinitionProposal) -> ProposedSupport:
        """Convert each independent assertion only after closing its citation inventory."""
        claim = proposal.support
        if claim.selector is not None:
            raise ValueError("invalid_whole_assertion")
        citations = {c.witness_id: c for c in proposal.citations}
        required = {w for a in (claim, *proposal.exceptions) for g in a.groups for w in g.witnesses}
        if (
            not required
            or len(citations) != len(proposal.citations)
            or required != citations.keys()
        ):
            raise ValueError("incomplete_witness_group")
        evidence = tuple(self._original(identity=w) for w in citations)
        if len({item.id for item in evidence}) != len(evidence):
            raise ValueError("duplicate_citation")
        body = proposal.content.body
        for citation in proposal.citations:
            if isinstance(citation.selection, RecordClaim):
                self._record(body=body, record=citation.selection, citations=citations)
        children: list[AttributionException] = []
        for child in proposal.exceptions:
            if child.selector is None:
                raise ValueError("missing_selector")
            children.append(
                AttributionException(
                    selector=child.selector,
                    origin=replace(child.origin, run_id=self._scope.manifest.run_id),
                    qualifications=child.qualifications,
                    evidence=self._groups(proposal=proposal, assertion=child, citations=citations),
                )
            )
        result = ProposedSupport(
            origin=replace(claim.origin, run_id=self._scope.manifest.run_id),
            qualifications=claim.qualifications,
            exceptions=tuple(children),
            evidence=self._groups(proposal=proposal, assertion=claim, citations=citations),
        )
        check_inventory(
            body,
            proposal.content.meaning,
            result,
            evidence=evidence,
            project_id=evidence[0].source.project_id,
        )
        return result

    def _original(self, *, identity: IssuedWitnessId) -> Evidence:
        """Bind the witness to its processing, source role, locator and original citation."""
        item = self._issued.get(identity)
        if item is None:
            raise ValueError("unknown_witness")
        citation = self._citations.get(item.evidence_id)
        header = self._headers.get(item.capture_id)
        if (
            citation is None
            or header is None
            or header.source_role != item.source_role
            or header.source_id != item.source_id
            or header.revision_id != item.revision_id
            or header.processing_fingerprint != item.fingerprint
            or citation.source.source_id != item.source_id
            or citation.source.revision_id != item.revision_id
            or citation.locator != item.locator
            or citation.processing.fingerprint != item.fingerprint
            or Hashing.hash_bytes(content=RecordCodec.encode(value=citation))
            != item.citation_digest
        ):
            raise ValueError("unknown_witness")
        return citation

    def _groups(
        self,
        *,
        proposal: DefinitionProposal,
        assertion: ProposalAssertion,
        citations: dict[IssuedWitnessId, ProposalCitation],
    ) -> tuple[WitnessGroup, ...]:
        """Retain group order and distinguish qualification witnesses from direct support."""
        if assertion.origin.run_id not in (None, self._scope.manifest.run_id):
            raise ValueError("foreign_run")
        direct = (
            WitnessRole.DIRECT
            if assertion.origin.basis is EvidenceBasis.DOCUMENTED
            else WitnessRole.INFERENCE
        )
        # A lookup key retains that role across selected and alternative groups.
        lookups = {
            c.selection.join
            for c in citations.values()
            if isinstance(c.selection, RecordClaim) and c.selection.join is not None
        }
        restricted = self._restriction(proposal=proposal, selector=assertion.selector)
        groups: list[WitnessGroup] = []
        for group in assertion.groups:
            if (
                not set(group.qualifying) <= set(group.witnesses)
                or len(set(group.qualifying)) != len(group.qualifying)
                or (group.qualifying and not assertion.qualifications)
            ):
                raise ValueError("incomplete_witness_group")
            self._material(
                body=proposal.content.body,
                restricted=restricted,
                group=group,
                lookups=lookups,
                citations=citations,
            )
            groups.append(
                WitnessGroup(
                    selected=group.selected,
                    witnesses=tuple(
                        EvidenceWitness.cite(
                            evidence=self._citations[self._issued[w].evidence_id],
                            meaning=proposal.content.meaning,
                            selector=assertion.selector,
                            role=WitnessRole.QUALIFICATION if w in group.qualifying else direct,
                        )
                        for w in group.witnesses
                    ),
                )
            )
        return tuple(groups)

    def _material(
        self,
        *,
        body: DefinitionBody,
        restricted: bool,
        group: ProposalGroup,
        lookups: set[IssuedWitnessId],
        citations: dict[IssuedWitnessId, ProposalCitation],
    ) -> None:
        """Qualifiers and record observations alone cannot establish restrictions."""
        material = set(group.witnesses) - set(group.qualifying)
        if not material:
            raise ValueError("incomplete_witness_group")
        if isinstance(body, RelationshipDefinition):
            records = self._record_keys(group=group, citations=citations)
            material -= lookups
            # A row can establish the link itself. A lookup alone cannot.
            if not material:
                raise ValueError("observed_restriction")
            material -= records
        if restricted and all(
            self._issued[w].source_role == "observed_practice" or self._issued[w].kind == "table"
            for w in material
        ):
            raise ValueError("observed_restriction")

    def _record_keys(
        self, *, group: ProposalGroup, citations: dict[IssuedWitnessId, ProposalCitation]
    ) -> set[IssuedWitnessId]:
        """Require complete joins inside each alternative, including qualification evidence."""
        records: set[IssuedWitnessId] = set()
        tables: set[IssuedWitnessId] = set()
        members = set(group.witnesses)
        for key in members:
            selection = citations[key].selection
            if isinstance(selection, RecordClaim):
                records.add(key)
                if selection.join is not None:
                    if (
                        selection.join == key
                        or selection.join not in members
                        or selection.join in group.qualifying
                    ):
                        raise ValueError("record_join")
                    records.add(selection.join)
            elif self._issued[key].kind == "table":
                tables.add(key)
        if tables - records:
            raise ValueError("record_role")
        return records

    @staticmethod
    def _restriction(*, proposal: DefinitionProposal, selector: AttributionSelector | None) -> bool:
        """Charge restrictions to their own assertion or to the remaining parent support."""
        body = proposal.content.body
        # Each exception needs its own sufficient groups and must pass check_inventory.
        covered: set[tuple[AttributionPart, str]] = (
            {
                (child.selector.part, child.selector.key)
                for child in proposal.exceptions
                if child.selector is not None
            }
            if selector is None
            else set()
        )
        if isinstance(body, RelationshipDefinition):
            return selector is not None or any(
                (part, bound) not in covered
                for part in (AttributionPart.OUTGOING, AttributionPart.INCOMING)
                for bound in ("minimum", "maximum")
            )
        if isinstance(body, (ConceptDefinition, StructuredValueDefinition)):
            if selector is None:
                if isinstance(body, ConceptDefinition) and any(
                    (AttributionPart.KEY, key.id.value) not in covered for key in body.keys
                ):
                    return True
                attributes = (
                    item
                    for item in body.attributes
                    if (AttributionPart.ATTRIBUTE, item.id.value) not in covered
                )
            elif selector.part is AttributionPart.ATTRIBUTE:
                attributes = (item for item in body.attributes if item.id.value == selector.key)
            else:
                return selector.part is AttributionPart.KEY
            return any(
                item.required or item.min_items is not None or item.max_items is not None
                for item in attributes
            )
        return selector is None and (
            (isinstance(body, RuleDefinition) and body.cardinality is not None)
            or (
                isinstance(body, ValueSetDefinition)
                and body.membership is ValueSetMembership.CLOSED
            )
        )

    @staticmethod
    def _record(
        *,
        body: DefinitionBody,
        record: RecordClaim,
        citations: dict[IssuedWitnessId, ProposalCitation],
    ) -> None:
        """Require the declared direction and an equal typed key on any cross-record join."""
        if (
            not isinstance(body, RelationshipDefinition)
            or record.source_id != body.source_concept_id
            or record.target_id != body.target_concept_id
        ):
            raise ValueError("record_role")
        for part in (record.anchor, record.source, record.target):
            value = part.value if isinstance(part, CellClaim) else part.quote
            if value is None or (type(value) is str and not value.strip()):
                raise ValueError("record_role")
        if record.join is not None:
            other = citations.get(record.join)
            if other is None or not isinstance(other.selection, (TextClaim, CellClaim)):
                raise ValueError("record_join")
            left = (
                record.target.value if isinstance(record.target, CellClaim) else record.target.quote
            )
            right = (
                other.selection.value
                if isinstance(other.selection, CellClaim)
                else other.selection.quote
            )
            if cell_value(value=left) != cell_value(value=right):
                raise ValueError("record_join")

    @staticmethod
    def claims(*, batch: ProposalBatch) -> tuple[WitnessClaim, ...]:
        """Expand one record within a citation, never across proposals or groups."""
        requests: list[WitnessClaim] = []
        for proposal in batch.proposals:
            for c in proposal.citations:
                selection = c.selection
                if isinstance(selection, RecordClaim):
                    requests.extend(
                        WitnessClaim(witness_id=c.witness_id, role=role, selector=selector)
                        for role, selector in (
                            ("anchor", selection.anchor),
                            ("source", selection.source),
                            ("target", selection.target),
                        )
                    )
                else:
                    requests.append(WitnessClaim(witness_id=c.witness_id, selector=selection))
        return tuple(requests)
