# ---
# jupyter:
#   jupytext:
#     cell_metadata_filter: tour_id,tags
#     formats: ipynb,py:percent
#     notebook_metadata_filter: kernelspec,language_info,jupytext
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.6
#   kernelspec:
#     display_name: domain-kernel (3.13.x)
#     language: python
#     name: python3
#   language_info:
#     codemirror_mode:
#       name: ipython
#       version: 3
#     file_extension: .py
#     mimetype: text/x-python
#     name: python
#     nbconvert_exporter: python
#     pygments_lexer: ipython3
#     version: 3.13.12
# ---

# %% [markdown] tour_id="tour-introduction"
# # Buying a home — what changed before closing?
#
# Build a mortgage ontology from two official CFPB sample PDFs. You will ingest the
# files, inspect evidence, review a discovery draft, and publish a model another
# application can open. Then use the closing disclosure to evolve the model.
#
# From the checkout or tour archive, prepare a Python 3.13+ environment with
# `uv sync --locked --group notebook --extra documents --extra ontology`.
# Use that interpreter as your Jupyter kernel and select **Run All**. See the
# [run guide](README.md) for installed-wheel setup.
#
# The documents and SDK operations are real. **Discovery uses labelled scripted
# responses.** You can run the whole notebook offline without a provider key.
#
# <a id="evidence"></a>
# ## Read the evidence
#
# Both disclosures describe the same sample loan. Start with the estimate, then
# check what happens to closing costs and cash to close on the final form.
# The [CFPB sample forms](https://www.consumerfinance.gov/compliance/compliance-resources/mortgage-resources/tila-respa-integrated-disclosures/forms-samples/)
# include a cover that explains how to read each document.
# We capture the covers, the first printed form pages, and the final cash-to-close
# table. The documents are bundled with the tour so you can reopen the exact source.

# %% tags=["sdk"] tour_id="mortgage-workspace"
import sys
from pathlib import Path

here = Path.cwd()
checkout = next((path for path in (here, *here.parents) if (path / "uv.lock").is_file()), here)
if str(checkout) not in sys.path:
    sys.path.insert(0, str(checkout))

from domain_kernel import (
    PDF,
    Client,
    ClientConfiguration,
    ClientIntegrations,
    ContentHash,
    DoclingParser,
    DocumentSpan,
    IssueSeverity,
    ModelKind,
    ModelNotFoundError,
    ProjectNotFoundError,
    ReaderLocation,
)
from domain_kernel.configuration import FilesystemReader, Retention
from examples.notebooks import mortgage_replay
from examples.notebooks._preview.workspaces import select_demo_workspace

form_page = 2  # The first printed form page follows the PDF cover.
documents = Path(mortgage_replay.__file__).parent / "fixtures" / "mortgage"
workspace = select_demo_workspace(name="mortgage-cfpb-v1", directory=checkout)
replay = mortgage_replay.MortgageReplayGateway()
author, reviewer, publisher = "demo:author", "demo:reviewer", "demo:publisher"
config = ClientConfiguration(
    base_dir=workspace,
    readers=[FilesystemReader(name="mortgage-documents", root=documents)],
    retention=Retention(extracted_text=True),
    model_gateway=replay,
)
client = Client(
    actor=author,
    config=config,
    integrations=ClientIntegrations(format_parsers={"pdf": DoclingParser()}),
)

try:
    project = await client.get_project(name="home-purchase")
except ProjectNotFoundError:
    project = await client.create_project(name="home-purchase")

try:
    model = await project.get_model(name="mortgage-disclosures")
except ModelNotFoundError:
    model = await project.create_model(
        name="mortgage-disclosures",
        description="Describe mortgage disclosures and compare the same loan across documents.",
        kind=ModelKind.PROPOSED,
    )

review_project = await Client(actor=reviewer, config=config).get_project(name=project.name)
release_project = await Client(actor=publisher, config=config).get_project(name=project.name)
model = await review_project.get_model(name=model.info.name)

print(f"SQLite workspace · {workspace.name}")
print("Discovery mode · scripted replay over real CFPB sample PDFs")

# %% tags=["sdk"] tour_id="mortgage-estimate-evidence"
estimate = await project.ingest_source(
    name="loan-estimate",
    source=PDF(
        location=ReaderLocation(reader="mortgage-documents", path="loan-estimate.pdf"),
        expected_hash=ContentHash(
            value="sha256:243551dbce6362e616328924eaf5b1818b734883d43ec91a73c160e5da52b385"
        ),
        pages=[1, 2],
    ),
    idempotency_key="estimate-pdf-v1",
)

estimate_citation = next(
    item
    for item in estimate.evidence
    if isinstance(item.locator, DocumentSpan) and item.locator.page == form_page
)
# Reopen persisted text through a client with no model gateway.
reader = Client(config=ClientConfiguration(base_dir=workspace))
reader_project = await reader.get_project(name=project.name)
estimate_page = await reader_project.get_evidence(evidence=estimate_citation)

print("Loan Estimate · PDF page 2 reopened from SQLite")
lines = estimate_page.excerpt.splitlines()
for index, line in enumerate(lines):
    if "Estimated Closing Costs" in line or "Estimated Cash to Close" in line:
        print(line, lines[index + 1].split(maxsplit=1)[0], sep=" · ")

# %% [markdown] tour_id="mortgage-discovery-intro"
# <a id="draft"></a>
# ## Discover what the document means
#
# Ask a focused question and pass the exact source revision to `discover()`.
# The draft contains proposed meanings and relationships with evidence. Review
# cases let you decide which meanings belong in the model. The sample response
# deliberately conflates two terms so you can see how to correct it.

# %% tags=["sdk"] tour_id="mortgage-discover-estimate"
from domain_kernel import CompetencyQuestion, SchemaDiscoveryOptions

estimate_run = await model.discover(
    sources=[estimate.revision],
    schema_options=SchemaDiscoveryOptions(
        competency_questions=[
            CompetencyQuestion(
                id="estimate-forms",
                text="What does a Loan Estimate describe, and what do its figures mean?",
            )
        ]
    ),
    idempotency_key="discover-estimate-v1",
)
estimate_cases = (await model.list_review_cases(run_id=estimate_run.id)).items
if estimate_run.discovery_id is None or not estimate_cases:
    raise ValueError("Inspect the Loan Estimate discovery failures before reviewing the draft.")
print("Loan Estimate discovery · cited review cases")
for case in sorted(estimate_cases, key=lambda item: item.definitions[0].name):
    for definition in case.definitions:
        print(f"{definition.name} · {definition.meaning}")
print("Discovery proposes concepts and relationships for review.")

# %% [markdown] tour_id="mortgage-review-intro"
# <a id="review"></a>
# ## Review the meaning and author the contract
#
# Reopen the evidence for the mistaken proposal. The form lists closing costs
# separately and includes them in the cash-to-close calculation. Preview the
# correction and submit it as the reviewer. Keep the exact citation and reason.
#
# Next add typed fields. Here the application chooses which fields to require and
# how to represent the amounts. Those choices are reviewed alongside the discovered
# meanings.

# %% tags=["sdk"] tour_id="mortgage-review"
from collections.abc import Sequence

from domain_kernel import (
    AcceptChanges,
    CaseStatus,
    ConceptDefinition,
    DiscoveryRunId,
    EditDefinition,
    Evidence,
    EvidenceBasis,
    EvidenceWitness,
    ProposedSupport,
    SourcedOrigin,
    WitnessGroup,
    WitnessRole,
)


def documented(
    *, meaning: str, evidence: Sequence[Evidence], run_id: DiscoveryRunId | None = None
) -> ProposedSupport:
    """Bind the selected passages to the meaning that the reviewer sees."""
    return ProposedSupport(
        origin=SourcedOrigin(basis=EvidenceBasis.DOCUMENTED, run_id=run_id),
        evidence=(
            WitnessGroup(
                witnesses=tuple(
                    EvidenceWitness.cite(evidence=item, meaning=meaning, role=WitnessRole.DIRECT)
                    for item in evidence
                )
            ),
        ),
    )


for listed in sorted(estimate_cases, key=lambda item: item.definitions[0].kind.value):
    case = await model.get_review_case(case_id=listed.id)
    if case.status is not CaseStatus.PENDING:
        continue

    proposal = next((item for item in case.definitions if item.name == "cash-to-close"), None)
    if proposal is not None:
        citation = await project.get_evidence(evidence=case.evidence[0])
        if "Cash to Close" not in citation.excerpt:
            raise ValueError("Open the source passage that distinguishes cash to close.")
        corrected = "The amount the borrower brings to closing after credits and adjustments."
        decision = EditDefinition(
            support=documented(meaning=corrected, evidence=case.evidence, run_id=estimate_run.id),
            definition_id=proposal.id,
            name=proposal.name,
            display_name=proposal.display_name,
            aliases=proposal.aliases,
            terminology=proposal.terminology,
            meaning=corrected,
            body=ConceptDefinition(),
            reason="The form shows cash to close as a separate figure that includes closing costs.",
        )
    else:
        decision = EditDefinition(
            support=documented(
                meaning=case.definitions[0].meaning, evidence=case.evidence, run_id=estimate_run.id
            ),
            reason="The cited sample supports this meaning or relationship.",
        )

    impact = await model.preview_decision(case=case, decision=decision)
    if impact.blockers:
        message = f"Resolve the review blockers: {impact.blockers}"
        raise ValueError(message)
    _ = await model.record_decision(case=case, decision=decision)

cash = await model.get_concept(name="cash-to-close")
costs = await model.get_concept(name="closing-costs")
if cash.id == costs.id:
    raise ValueError("Keep cash to close and closing costs as separate meanings.")
print(f"Reviewed Cash to close · {cash.meaning}")
print(f"Reviewed Closing costs · {costs.meaning}")

# %% tags=["sdk"] tour_id="mortgage-author-estimate"
from domain_kernel import (
    AttributeDefinition,
    KeyDefinition,
    MapToPlannedDefinition,
)

model = await review_project.get_model(name=model.info.name)
estimate_type = await model.get_concept(name="loan-estimate")
loan_type = await model.get_concept(name="mortgage-loan")
if not estimate_type.attributes:
    builder = await model.draft_changes()
    loan_number = AttributeDefinition.string(name="loan-number", required=True)
    builder.edit_concept(
        concept=loan_type,
        attributes=[loan_number],
        keys=[KeyDefinition(name="loan-number-key", attributes=[loan_number.id])],
    )
    staged = estimate_type
    for field in ("loan-amount", "interest-rate", "closing-costs", "cash-to-close"):
        _ = builder.add_attribute(
            concept=staged, attribute=AttributeDefinition.decimal(name=field, required=True)
        )
        staged = builder.get_concept(concept_id=staged.id)
    # Confirm the cited meanings against the revised definitions in the same review.
    shaped = {definition.name: definition for definition in (loan_type, estimate_type)}
    for source_case in estimate_cases:
        revised = shaped.get(source_case.definitions[0].name)
        if revised is None:
            continue

        builder.revise_support(
            definition=revised,
            support=documented(meaning=revised.meaning, evidence=revised.evidence),
            evidence=revised.evidence,
        )
        reviewed_case = await model.get_review_case(case_id=source_case.id)
        builder.correct_mapping(
            case=reviewed_case,
            proposal_ids=reviewed_case.proposal_ids,
            decision=MapToPlannedDefinition(
                definition_id=revised.id,
                reason="The added fields preserve the meaning of the cited source.",
            ),
        )

    plan = builder.build_change_plan(
        reason="Use one reviewed loan identifier and four exact decimal fields in the app."
    )
    case = await model.propose_change_plan(plan=plan)
    decision = AcceptChanges(reason=plan.reason)
    impact = await model.preview_decision(case=case, decision=decision)
    if impact.blockers:
        message = f"Resolve the review blockers: {impact.blockers}"
        raise ValueError(message)
    _ = await model.record_decision(case=case, decision=decision)

print("Reviewed schema · loan identifier and four required decimal fields")

# %% [markdown] tour_id="mortgage-publish-intro"
# <a id="publish"></a>
# ## Publish, evolve, and hand off the ontology
#
# Compile the reviewed model and publish an immutable estimate release. Then
# ingest the closing disclosure and ask discovery to reuse the same loan.
# The second release adds the final document and its comparison relationship.
# The original estimate model remains available by version.

# %% tags=["sdk"] tour_id="mortgage-publish-estimate"
model = await review_project.get_model(name=model.info.name)
release_model = await release_project.get_model(name=model.info.name)
published = {item.version for item in (await model.list_versions()).items}
if "1.0.0" not in published:
    candidate = await model.compile()
    validation = await model.validate(candidate=candidate)
    if any(issue.severity is IssueSeverity.ERROR for issue in validation.issues):
        message = f"Resolve the release findings: {validation.issues}"
        raise ValueError(message)
    preparation = await model.prepare_publication(idempotency_key="prepare-1")
    first = await release_model.publish(
        publication=preparation,
        version="1.0.0",
        reason="Publish the reviewed Loan Estimate model.",
    )
else:
    first = await model.get_version(version="1.0.0")

print(f"Published estimate model · {first.version}")

# %% tags=["sdk"] tour_id="mortgage-discover-closing"
closing = await project.ingest_source(
    name="closing-disclosure",
    source=PDF(
        location=ReaderLocation(reader="mortgage-documents", path="closing-disclosure.pdf"),
        expected_hash=ContentHash(
            value="sha256:606a93c8baaca815439822df5cf8c78cbb2dcf6cc4af5aa291a459c7917e4173"
        ),
        pages=[1, 2, 4],
    ),
    idempotency_key="closing-pdf-v1",
)

closing_run = await model.discover(
    sources=[closing.revision],
    schema_options=SchemaDiscoveryOptions(
        competency_questions=[
            CompetencyQuestion(
                id="closing-forms",
                text=(
                    "How does a Closing Disclosure describe the loan and relate to the estimate?"
                ),
            )
        ]
    ),
    idempotency_key="discover-closing-v1",
)
closing_cases = (await model.list_review_cases(run_id=closing_run.id)).items
if closing_run.discovery_id is None or not closing_cases:
    raise ValueError(
        "Inspect the Closing Disclosure discovery failures before reviewing the draft."
    )

for listed in sorted(closing_cases, key=lambda item: item.definitions[0].kind.value):
    case = await model.get_review_case(case_id=listed.id)
    if case.status is CaseStatus.PENDING:
        decision = EditDefinition(
            support=documented(
                meaning=case.definitions[0].meaning, evidence=case.evidence, run_id=closing_run.id
            ),
            reason="The closing disclosure identifies the loan and compares the estimate.",
        )
        impact = await model.preview_decision(case=case, decision=decision)
        if impact.blockers:
            message = f"Resolve the review blockers: {impact.blockers}"
            raise ValueError(message)
        _ = await model.record_decision(case=case, decision=decision)

print("Closing Disclosure discovery · reused Mortgage loan and Loan Estimate")

# %% tags=["sdk"] tour_id="mortgage-publish-closing"
model = await review_project.get_model(name=model.info.name)
closing_type = await model.get_concept(name="closing-disclosure")
if not closing_type.attributes:
    builder = await model.draft_changes()
    staged = closing_type
    for field in ("loan-amount", "interest-rate", "closing-costs", "cash-to-close"):
        _ = builder.add_attribute(
            concept=staged, attribute=AttributeDefinition.decimal(name=field, required=True)
        )
        staged = builder.get_concept(concept_id=staged.id)

    builder.revise_support(
        definition=closing_type,
        support=documented(meaning=closing_type.meaning, evidence=closing_type.evidence),
        evidence=closing_type.evidence,
    )
    source_case = next(
        case for case in closing_cases if case.definitions[0].name == closing_type.name
    )
    reviewed_case = await model.get_review_case(case_id=source_case.id)
    builder.correct_mapping(
        case=reviewed_case,
        proposal_ids=reviewed_case.proposal_ids,
        decision=MapToPlannedDefinition(
            definition_id=closing_type.id,
            reason="The added fields preserve the meaning of the cited Closing Disclosure.",
        ),
    )
    plan = builder.build_change_plan(
        reason="Capture the same four figures on the final disclosure."
    )
    case = await model.propose_change_plan(plan=plan)
    decision = AcceptChanges(reason=plan.reason)
    impact = await model.preview_decision(case=case, decision=decision)
    if impact.blockers:
        message = f"Resolve the review blockers: {impact.blockers}"
        raise ValueError(message)
    _ = await model.record_decision(case=case, decision=decision)

model = await review_project.get_model(name=model.info.name)
if "1.1.0" not in published:
    preparation = await model.prepare_publication(idempotency_key="prepare-2")
    release = await release_model.publish(
        publication=preparation,
        version="1.1.0",
        reason="Add the Closing Disclosure and its comparison with the estimate.",
    )
else:
    release = await model.get_version(version="1.1.0")

changes = await model.diff(before=first, after=release)
print(f"Published closing model · {release.version}")
print(f"Both releases remain available · {first.version} and {release.version}")
print("Reviewable model diff")
for change in changes.changes:
    print(change.kind.value, ", ".join(item.name for item in (change.after or change.before)))

# %% [markdown] tour_id="mortgage-export-intro"
# The bundle carries the reviewed meanings, their identities, and citations.
# The ontology is the RDF projection of those meanings. The SHACL shapes are a
# separate graph for checking consumer data. Export all three and reopen the
# bundle using its digest. Check each published obligation against the
# original records. An empty list means no further checks for this selection.
# A missing list leaves the receiver unable to establish conformance.

# %% tags=["sdk"] tour_id="mortgage-export"
from domain_kernel import (
    DomainModelBundle,
    Iri,
    JsonSchemaProjectionFormat,
    RdfGraphRole,
    RdfProjectionFormat,
    RelationshipDefinition,
    validate_bundle,
)

base_iri = Iri(value="https://example.org/mortgage-tutorial/")
rdf_request = RdfProjectionFormat(base_iri=base_iri)
if not release.assess_projection(format=rdf_request).exportable:
    raise ValueError("Inspect the projection findings before exporting the ontology.")
delivery = await model.export(
    bundle=release,
    store="artifacts",
    path="mortgage-1.1.0.bundle.json",
    idempotency_key="export-mortgage-bundle",
)
ontology_delivery = await model.export(
    bundle=release,
    format=rdf_request,
    role=RdfGraphRole.ONTOLOGY,
    store="artifacts",
    path="mortgage.ttl",
    idempotency_key="export-mortgage-rdf",
)
shapes_delivery = await model.export(
    bundle=release,
    format=rdf_request,
    role=RdfGraphRole.INSTANCE_SHAPES,
    store="artifacts",
    path="mortgage.shacl.ttl",
    idempotency_key="export-mortgage-shacl",
)
artifacts = workspace / ".domain-kernel" / "artifacts"
bundle_file = artifacts / delivery.key
ontology_file = artifacts / ontology_delivery.key
shapes_file = artifacts / shapes_delivery.key
bundle = DomainModelBundle.deserialize(
    payload=bundle_file.read_bytes(), expected_payload_hash=delivery.content_hash
)
if not validate_bundle(bundle=bundle).valid:
    raise ValueError("The delivered bundle did not validate.")
print(f"Complete published model · {bundle.version}")
definitions = {definition.id: definition for definition in bundle.content.definitions}
for definition in sorted(definitions.values(), key=lambda item: item.name):
    relation = definition.body
    if isinstance(relation, RelationshipDefinition):
        source_type = definitions[relation.source_concept_id]
        target_type = definitions[relation.target_concept_id]
        print(
            f"{source_type.display_name} — {definition.display_name} → {target_type.display_name}"
        )
print("Delivered ontology · mortgage.ttl")
print("Delivered instance shapes · mortgage.shacl.ttl")

# %% [markdown] tour_id="mortgage-consumer-intro"
# Now act as the receiving application. Read values from the cited form pages.
# Use the published JSON Schema to validate a sample record and show a missing-field
# failure. Then validate the same kind of record as RDF against the delivered SHACL
# shapes. The sample dollar amounts are application data.
# The final disclosure also shows which credits and payments changed the amount
# the borrower brings to closing.

# %% tags=["sdk"] tour_id="mortgage-compare"
import json
import re
from decimal import Decimal
from urllib.parse import unquote

from jsonschema import Draft202012Validator

closing_citation = next(
    item
    for item in closing.evidence
    if isinstance(item.locator, DocumentSpan) and item.locator.page == form_page
)
closing_page = await reader_project.get_evidence(evidence=closing_citation)


def form_value(*, label: str, excerpt: str) -> Decimal:
    """Read the first number following a label on this sample form page."""
    match = re.search(rf"^{re.escape(label)}\s*\n\$?([\d,.]+)", excerpt, flags=re.MULTILINE)
    if match is None:
        msg = f"The sample form does not contain {label!r}."
        raise ValueError(msg)

    return Decimal(match[1].replace(",", ""))


figures = {
    "loan-amount": form_value(label="Loan Amount", excerpt=closing_page.excerpt),
    "interest-rate": form_value(label="Interest Rate", excerpt=closing_page.excerpt),
    "closing-costs": form_value(label="Closing Costs", excerpt=closing_page.excerpt),
    "cash-to-close": form_value(label="Cash to Close", excerpt=closing_page.excerpt),
}
schema_request = JsonSchemaProjectionFormat(
    root=bundle.get_concept(name="closing-disclosure"), base_iri=base_iri
)
schema_delivery = await model.export(
    bundle=release,
    format=schema_request,
    store="artifacts",
    path="closing-disclosure.schema.json",
    idempotency_key="export-mortgage-json-schema",
)
schema_file = artifacts / schema_delivery.key
schema = json.loads(schema_file.read_bytes())
checks = schema["x-domain-kernel"]["consumer_obligations"]


definition_names = {item.id.value: item.name for item in bundle.content.definitions}


def explain_checks(duties: list[dict[str, object]]) -> None:
    """Identify the key and directed relationships that need cross-record checks."""
    for duty in duties:
        owner = duty["owner"]
        params = duty["parameters"]
        if not isinstance(owner, dict) or not isinstance(params, dict):
            raise TypeError("Restore the owner and parameters of each check.")
        name = definition_names[owner["definition_id"]]
        if duty["check"] == "key_enforcement":
            columns = ", ".join(field["name"] for field in params["attributes"])
            print(f"{name} · keep ({columns}) unique across records")
        elif duty["check"] == "relationship_enforcement":
            source = definition_names[params["source"]["definition_id"]]
            target = definition_names[params["target"]["definition_id"]]
            print(f"{name} · verify {source} → {target} and check counts", params["bounds"])
        else:
            raise ValueError("Inspect the additional check before using these records.")
    if not duties:
        print("No additional receiver checks for this selection.")


print("JSON receiver checks")
explain_checks(checks)
root = schema["$defs"][unquote(schema["$ref"].removeprefix("#/$defs/"))]
record = {
    "@id": "https://example.org/mortgage-tutorial/sample/closing",
    "@type": root["properties"]["@type"]["const"],
    **figures,
}
validator = Draft202012Validator(schema)
validator.validate(record)
incomplete = {key: value for key, value in record.items() if key != "cash-to-close"}
if validator.is_valid(incomplete):
    raise ValueError("The schema should require cash to close.")

print("JSON Schema · complete record passes; missing cash to close fails")
for label in ("Closing Costs", "Cash to Close"):
    before = form_value(label=f"Estimated {label}", excerpt=estimate_page.excerpt)
    after = form_value(label=label, excerpt=closing_page.excerpt)
    print(f"{label} · ${before:,.2f} → ${after:,.2f} (change {after - before:+,.2f} USD)")
print("Sources · Loan Estimate PDF page 2 and Closing Disclosure PDF page 2")

cash_table_page = 4  # Printed page 3 of the Closing Disclosure.
cash_table_citation = next(
    item
    for item in closing.evidence
    if isinstance(item.locator, DocumentSpan) and item.locator.page == cash_table_page
)
cash_table = await reader_project.get_evidence(evidence=cash_table_citation)
table_lines = cash_table.excerpt.splitlines()
print("Closing Disclosure · cash-to-close adjustments on PDF page 4")
adjustments = (
    "Closing Costs Paid Before Closing",
    "Seller Credits",
    "Adjustments and Other Credits",
)
for label in adjustments:
    # The line after the label is the estimate. The following line is the final value.
    final_value = table_lines[table_lines.index(label) + 2].split(" YES", maxsplit=1)[0]
    print(label, final_value, sep=" · ")

# %% [markdown] tour_id="mortgage-adjustments"
# The final form adds $1,658.10 in closing costs. It subtracts $29.80 already
# paid, $2,500 in seller credits, and $1,035.04 in other adjustments. The
# amount due at closing falls by $1,906.74.

# %% tags=["sdk"] tour_id="mortgage-shacl"
from pyshacl import validate as validate_shacl
from rdflib import RDF, Graph, Literal, URIRef

projection = bundle.project(format=rdf_request)
metadata = shapes_delivery.semantic
if (
    metadata is None
    or metadata.manifest != shapes_file.with_name(metadata.manifest_filename).read_bytes()
):
    raise ValueError("Restore the RDF manifest for this delivery.")
if metadata.manifest_hash != projection.manifest_hash:
    raise ValueError("Select the same reviewed release and graph settings.")
manifest = json.loads(metadata.manifest)
print("RDF receiver checks")
explain_checks(manifest["obligations"])
definition = bundle.get_concept(name="closing-disclosure")
terms = {
    tuple(binding.local_path): URIRef(binding.term_iri.value)
    for binding in projection.identities
    if binding.definition.definition_id == definition.id
}
facts = Graph()
disclosure = URIRef(str(record["@id"]))
_ = facts.add((disclosure, RDF.type, URIRef(projection.get_term_iri(definition=definition).value)))
for name, value in figures.items():
    field = definition.get_attribute(name=name)
    _ = facts.add((disclosure, terms[("attributes", field.id.value)], Literal(value)))

shapes = Graph().parse(source=str(shapes_file), format="turtle")
conforms, _, _ = validate_shacl(facts, shacl_graph=shapes, inference="none")
if not conforms:
    raise ValueError("The complete RDF record should pass the shape check.")
cash_field = definition.get_attribute(name="cash-to-close")
_ = facts.remove((disclosure, terms[("attributes", cash_field.id.value)], None))
conforms, _, _ = validate_shacl(facts, shacl_graph=shapes, inference="none")
if conforms:
    raise ValueError("The shape should require cash to close.")
print("SHACL · complete RDF record passes; missing cash to close fails")

# %% [markdown] tour_id="mortgage-next"
# ## Try your own documents
#
# Start with one PDF you can share with your model provider. Copy the starter
# below into a fresh notebook. Set the document path, provider model, and a
# question your model should answer. The [live discovery setup](README.md#live-discovery)
# explains how to install the gateway and pass your key.
#
# ```python
# import os
# from pathlib import Path
#
# from domain_kernel import (
#     PDF, Client, ClientConfiguration, ClientIntegrations, CompetencyQuestion,
#     DoclingParser, LiteLLMGateway, ModelKind, ReaderLocation, SchemaDiscoveryOptions,
# )
# from domain_kernel.configuration import FilesystemReader, Retention
#
# document = Path("/absolute/path/to/your-document.pdf")
# actor = "tutorial:author"
# client = Client(
#     actor=actor,
#     config=ClientConfiguration(
#         base_dir=Path("my-ontology-workspace").resolve(),
#         readers=[FilesystemReader(name="my-documents", root=document.parent)],
#         retention=Retention(extracted_text=True),
#         model_gateway=LiteLLMGateway(
#             model=os.environ["DOMAIN_KERNEL_DISCOVERY_MODEL"],
#             api_key=os.environ["OPENAI_API_KEY"],
#         ),
#     ),
#     integrations=ClientIntegrations(format_parsers={"pdf": DoclingParser()}),
# )
# project = await client.create_project(name="my-project")
# model = await project.create_model(
#     name="my-ontology",
#     description="Describe the terms my team uses in its source documents.",
#     kind=ModelKind.PROPOSED,
# )
# captured = await project.ingest_source(
#     name=document.stem,
#     source=PDF(location=ReaderLocation(reader="my-documents", path=document.name)),
# )
# run = await model.discover(
#     sources=[captured.revision],
#     schema_options=SchemaDiscoveryOptions(
#         competency_questions=[
#             CompetencyQuestion(id="main", text="What does this document say we need to track?")
#         ]
#     ),
# )
# cases = (await model.list_review_cases(run_id=run.id)).items
# for case in cases:
#     print([definition.name for definition in case.definitions])
#     for citation in case.evidence:
#         print((await project.get_evidence(evidence=citation)).excerpt)
# ```
#
# Use those citations to decide which proposals to accept or edit. Follow the
# review and publication cells to add typed fields, publish your first version,
# and export the RDF ontology.
#
# Restart this kernel and run the mortgage notebook again to reopen the same
# records and deliveries. For more adapters and modeling workflows, follow the
# [companion recipes](README.md#recipes).
