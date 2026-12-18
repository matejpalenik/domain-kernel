"""Independent, provider-free input and citation inventory for pure contract checks."""

from __future__ import annotations

from typing import TYPE_CHECKING

import domain_kernel as dk
from domain_kernel.discovery.application.policies.evidence.page_policy import PagePolicy
from domain_kernel.discovery.domain.value_objects.issued_evidence import IssuedEvidence
from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from tests.support.evidence_reader import LIMITS, text_entry

if TYPE_CHECKING:
    from domain_kernel.discovery.application.results.validated_batch import ValidatedBatch

from domain_kernel.discovery.application.policies.proposal_policy import ProposalPolicy

POLICY = text_entry(text="Use the declared purchasing policy for domestic orders.", position=1)
CITATION = POLICY.evidence
ENTRY = PagePolicy.measure(excerpt=POLICY)
WITNESS = dk.IssuedWitnessId("policy")
QUALIFICATION = dk.Qualification(kind=dk.QualificationKind.APPLICABILITY, clause="Domestic only.")
ISSUED = IssuedEvidence(
    witness_id=WITNESS,
    capture_id=dk.EvidenceCaptureId("policy"),
    source_id=CITATION.source.source_id,
    revision_id=CITATION.source.revision_id,
    fingerprint=CITATION.processing.fingerprint,
    evidence_id=CITATION.id,
    locator=CITATION.locator,
    source_role="policy",
    citation_digest=Hashing.hash_bytes(content=RecordCodec.encode(value=CITATION)),
    content_digest=ENTRY.digest,
    byte_length=ENTRY.size,
    characters=ENTRY.size,
    kind="text",
)
QUESTION = dk.CompetencyQuestion(id="q", text="How do we purchase goods?")
SCOPE = ProposalScope(
    manifest=dk.EvidenceManifest(
        run_id=dk.DiscoveryRunId("purchase"),
        invocation_id=dk.StrategyInvocationId("one"),
        digest=Hashing.hash_bytes(content=b"policy"),
        captures=(
            dk.EvidenceCapture(
                id=ISSUED.capture_id,
                source_id=ISSUED.source_id,
                revision_id=ISSUED.revision_id,
                processing_fingerprint=ISSUED.fingerprint,
                source_role=ISSUED.source_role,
                coverage=None,
                evidence_count=1,
            ),
        ),
        limits=LIMITS,
    ),
    purpose="Describe purchasing.",
    questions=(QUESTION,),
    limits=dk.ProposalLimits(),
    descriptor=dk.PipelineDescriptor(name="purchase", version="1", kinds=tuple(dk.DefinitionKind)),
    context=dk.DiscoveryContext(),
)


def local(key: str, *, scope: ProposalScope = SCOPE) -> dk.DefinitionId:
    """Construct a reference using the documented invocation algorithm."""
    return ProposalScope.local(manifest=scope.manifest, key=key)


def propose(
    key: str, body: dk.DefinitionBody, *, witness: dk.IssuedWitnessId = WITNESS
) -> dk.DefinitionProposal:
    """Declare one fully witnessed assertion and its required group separately."""
    return dk.DefinitionProposal(
        key=key,
        question_ids=("q",),
        content=dk.AuthoredContent(
            name=key,
            display_name=key.title(),
            meaning=f"Meaning of {key}.",
            body=body,
            aliases=(f"Other {key}",),
        ),
        citations=(dk.ProposalCitation(witness_id=witness),),
        support=dk.ProposalAssertion(
            origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED),
            groups=(dk.ProposalGroup(witnesses=(witness,)),),
            qualifications=(QUALIFICATION,),
        ),
    )


def batch(*proposals: dk.DefinitionProposal, scope: ProposalScope = SCOPE) -> dk.ProposalBatch:
    """Produce the expected independently closed question links."""
    return dk.ProposalBatch(
        invocation_id=scope.manifest.invocation_id,
        proposals=proposals,
        dispositions=(
            dk.DiscoveryAnswer(
                question_id="q",
                status=dk.AnswerStatus.SUPPORTED,
                proposal_keys=tuple(p.key for p in proposals),
                reason="Purchase policy.",
            ),
        ),
        outcome=dk.ProposalOutcome.COMPLETE,
    )


def validate(value: dk.ProposalBatch, *, scope: ProposalScope = SCOPE) -> ValidatedBatch:
    """Exercise the SDK policy with independently supplied, exact captured evidence."""
    return ProposalPolicy.validate(scope=scope, batch=value, issued=(ISSUED,), evidence=(CITATION,))
