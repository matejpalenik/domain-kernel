# Build a mortgage ontology from documents

[Open the interactive notebook](domain-kernel-tour.ipynb)

Start with two completed sample PDFs from the U.S. Consumer Financial
Protection Bureau. Ingest and cite the Loan Estimate, review a discovery
draft, and publish your first model. Then use the Closing Disclosure to
extend the model, compare closing costs and cash to close, and see why
the borrower can owe less at closing even when closing costs rise.

You will open the published bundle, export an RDF ontology and SHACL shapes,
and validate consumer data against the shapes and the JSON Schema. The final
section gives you a starter for trying the same workflow with your own PDF.

The tutorial parses the original sample PDFs with Docling and runs the
public Domain Kernel API against SQLite. Discovery uses scripted responses.
Once the environment is installed, the full notebook runs offline without
an API key. The [source manifest](fixtures/sources.json) records both CFPB
editions, their SHA-256 digests, and the cited form page.

The current tour uses two provisional alpha settings from
`domain_kernel.configuration` for file access and retention. The remote adapter
recipe below also uses alpha settings. Only `domain_kernel` is a supported import
root. The setup and tutorial updates in #96 and #97 will replace these imports.

## Run from a checkout

From the repository root, install the notebook environment:

```sh
uv sync --locked --group notebook --extra documents --extra ontology
```

In VS Code, open `examples/notebooks/domain-kernel-tour.ipynb`. Select the
project interpreter `.venv/bin/python` (`.venv/Scripts/python.exe` on
Windows) as the kernel and choose **Run All**.

For JupyterLab or Notebook 7, also install the frontend group:

```sh
uv sync --locked --group notebook --group notebook-frontend --extra documents --extra ontology
PYTHONPATH="$PWD" uv run --locked --no-sync jupyter lab
```

Open the notebook from the file browser. Use `jupyter notebook` in the second
command to start Notebook 7.

The database and exported files are stored under
`local/notebook-tour/mortgage-cfpb-v1/`. Run All again after restarting the
same kernel to reopen both releases and their deliveries. For a new
workspace, change the name passed to `select_demo_workspace` in the first cell.

## Run from a release archive

Download the wheel and `domain-kernel-tour-<version>.zip` from the same
release and check both against `SHA256SUMS`. Extract the ZIP and run these
commands from its root:

```sh
uv sync --locked --no-install-project --no-default-groups --group notebook --extra documents --extra ontology
uv pip install --python .venv/bin/python --no-deps "/absolute/path/to/domain_kernel-<version>-py3-none-any.whl"
```

Replace `<version>` with the downloaded wheel version. Select the extracted
archive's interpreter as your notebook kernel. For JupyterLab or Notebook 7,
include `--group notebook-frontend` during sync and use the launch command
above. Run companion recipes with `uv run --locked --no-sync` from this
prepared environment.

## Recipes

| If you need to… | Start here |
|---|---|
| Parse the original AI Act PDFs or an ELI workbook | [Legislative originals](#legislative-originals), [Docling](#document-parser-resources), [tabular sources](#tabular-resources) |
| Discover an ontology from your own PDF or run the separate pinned corpus | [Live discovery with LiteLLM](#live-discovery) |
| Reuse definitions or load an ontology | [Reference packs and dependencies](#reference-packs-and-dependencies), [ontology resources](#ontology-resources) |
| Classify a reviewed ontology or extract a STAR module | [Formal reasoning](#optional-formal-reasoning), [locality extraction](#optional-locality-module-extraction) |
| Share a model with ERP, FDE or GraphRAG | [Manufacturing and independent hosts](#manufacturing-and-independent-hosts) |
| Run on another backend or verify recovery | [PostgreSQL](#postgresql), [S3 and SharePoint](#s3-and-sharepoint), [restart verification](#verify-the-walkthrough) |

### Reference packs and dependencies

Run focused examples through the SDK's integration suite. The tests create
disposable workspaces, compose and reload packs, and review an upgrade against two
exact published versions. Run them from a checkout:

```sh
uv run --locked pytest \
  tests/integration/reference_packs/test_reference_catalog.py \
  tests/integration/modeling/test_reference_pack_selection.py \
  tests/integration/review/test_reference_pack_change.py \
  tests/integration/modeling/test_published_dependencies.py
```

### Manufacturing and independent hosts

The companion recipe uses PDF page 32 of the Atlas Copco LFx 2.0 instruction book and page 1
of the U.S. Department of Energy compressed-air maintenance tip sheet. The
[publisher manifest](fixtures/manufacturing-acquisition.json) records both editions, pages and
digests. Docling parses the original pages. A labelled replay supplies a deliberately
misclassified product type, which the example reviewer corrects against the publisher citation.
The plant asset key, maintenance statuses and pressure collection bound are application choices.

Prepare the `documents`, `ontology` and `linkml` extras and use the commands below in the
locked checkout or the prepared tour archive. The notebook tooling group supplies the example
ERP host's JSON Schema validator.

```sh
manufacturing_originals="$PWD/local/manufacturing-originals"
manufacturing_delivery="$PWD/local/manufacturing-delivery"
uv run --locked --no-sync python -m examples.notebooks.originals --group manufacturing \
  --directory "$manufacturing_originals" --download
uv run --locked --no-sync python -m examples.manufacturing_quickstart \
  --originals "$manufacturing_originals" --output "$manufacturing_delivery"
uv run --locked --no-sync python -m examples.embedding_acceptance --delivery "$manufacturing_delivery"
```

The FDE host creates a new workspace and reviews a transferred maintenance-record shape. The
ERP host validates an asset against the delivered schema and inspects the compound key obligation.
RDF preflight reports the structured set equality limit. An explicitly reviewed derivation
scopes the GraphRAG contract to asset identities and relationships, retaining its exact baseline
pin. GraphRAG validates its own sample asset against that release's instance shapes. The primary
manufacturing bundles retain the exact previous and corrected pressure bounds.

### Legislative originals

Provision the originals from the publishers before running a parser or gateway recipe. The helper
writes an absent file only after verifying its byte length and SHA-256 against the checked-in
[acquisition manifest](fixtures/acquisition.json). It also checks existing files and rejects a
missing or substituted edition. The original PDFs are provisioned separately from the repository.

```sh
export DOMAIN_KERNEL_TOUR_ORIGINALS="$HOME/.cache/domain-kernel-tour/originals"
uv run --locked --group notebook python -m examples.notebooks.originals \
  --directory "$DOMAIN_KERNEL_TOUR_ORIGINALS" --download
```

Omit `--download` to verify an existing tree offline. Use this directory for
the legislative Docling and live discovery recipes below.

### Ontology resources

Provision the ELI, SKOS and DPV inputs from the
[ontology acquisition manifest](fixtures/ontology-acquisition.json).

```sh
export DOMAIN_KERNEL_TOUR_ONTOLOGIES="$PWD/local/tour-originals"
uv run --locked --group notebook --extra ontology python -m examples.notebooks.originals \
  --group ontologies --directory "$DOMAIN_KERNEL_TOUR_ONTOLOGIES" --download
uv run --locked --extra ontology pytest tests/integration/modeling/interchange/test_ontology_loading.py tests/integration/modeling/test_formal_adoption.py
```

The `lomo` acquisition group provides the LOMO ontology, its import closure and its
companion instance shapes for specialist formal work.

### Document parser resources

To parse original sources, set `DOMAIN_KERNEL_TOUR_ORIGINALS` as above and install the documents
extra. The English Act and Commission guidance use the native PDF pipeline. The WEC PDF needs
OCR on its selected page.

```sh
export DOMAIN_KERNEL_TOUR_DOCLING_MODELS="$HOME/.cache/domain-kernel-tour/docling-models"
uv run --locked --extra documents docling-tools models download layout tableformer rapidocr \
  --rapidocr-backend-lang torch:en --output-dir "$DOMAIN_KERNEL_TOUR_DOCLING_MODELS"
```

The SDK fingerprints the supplied model files and records that digest alongside the original
file revision and Docling engine versions. Parse the selected pages and resolve their citations:

```sh
uv run --locked --group notebook --extra documents python -m examples.notebooks.inspect_originals \
  --originals "$DOMAIN_KERNEL_TOUR_ORIGINALS" --models "$DOMAIN_KERNEL_TOUR_DOCLING_MODELS"
```

### Live discovery

To try the notebook's own-document starter, add the `inference` extra
to your environment. Set `DOMAIN_KERNEL_DISCOVERY_MODEL` to an
OpenAI-compatible model that supports structured responses and supply
`OPENAI_API_KEY` through your kernel's environment. Choose a document your
provider is allowed to receive. The live gateway sends captured text from that
document to the selected endpoint.

```sh
uv sync --locked --group notebook --extra documents --extra ontology --extra inference
```

The `discovery-workflow` extra keeps older installation commands valid. The SDK now
runs the same ordered stages and restores their checkpoints without an external
graph runtime. The existing `LangGraphDiscoveryGateway` name remains available.

The separate AI Act smoke check submits one verified page through standalone
proposal extraction. It uses LiteLLM with `openai/gpt-6-luna` and reasoning
effort `none`.

Put `OPENAI_API_KEY` in the Git-ignored repository-root `.env`. The runner reads that variable
explicitly and passes it only to the official OpenAI endpoint. It writes the outcome and
reported usage to `local/discovery-luna-smoke.json`.

```sh
uv run --locked --extra inference --extra documents python -m examples.notebooks.live_discovery \
  --originals "$DOMAIN_KERNEL_TOUR_ORIGINALS"
```

The integrated runner uses v23 to discover from the pinned English AI Act and
Commission guidance. It checks lookup names and citation pages and reopens reviewed
releases when the required meanings are available. Private receipts are saved in
`local/v23-live-discovery-integrated/`.

```sh
uv run --locked --extra inference --extra documents python -m examples.notebooks.live_journey \
  --originals "$DOMAIN_KERNEL_TOUR_ORIGINALS"
```

The shared campaign ledger reserves at most 1 million input tokens and 100,000 output tokens
across smoke, integrated, and release runs. Each attempt reserves before calling the provider.
Unknown usage stays reserved. Observed usage replaces its reservation after a response. If the
endpoint, schema, key, or budget prevents the run, the receipt marks the live evidence incomplete.

Use `LiteLLMGateway(model=..., api_base=..., api_key=...)` in a host client to configure another
OpenAI-compatible endpoint that supports the structured response contract. Supply that endpoint's
own key.

### PostgreSQL

The standalone PostgreSQL recipe reviews and publishes the same recruitment system shape in SQLite and PostgreSQL, then
reopens both with independent clients and retries the exact publication intent. PostgreSQL
uses SQLAlchemy's async Psycopg dialect from the optional `postgres` extra.

Set `DOMAIN_KERNEL_TOUR_POSTGRES_DSN` to a PostgreSQL connection URI for a disposable database.
Choose a dedicated namespace with `DOMAIN_KERNEL_TOUR_POSTGRES_SCHEMA`, which defaults to
`domain_kernel_tour`. An operator must initialize it before the kernel opens a workspace.
The test command below provisions a disposable schema with a private operator
helper. Keep that step out of application code. Public provisioning and
reopening belong to [#77](https://github.com/matejpalenik/domain-kernel/issues/77).

```sh
uv sync --locked --group notebook --extra ontology --extra linkml --extra documents \
  --extra s3 --extra sharepoint --extra postgres
uv run --locked --no-sync python -m examples.notebooks.postgres_tour --verify
```

The SDK selects the named schema through
`PostgreSQL(dsn=Env(env="DOMAIN_KERNEL_TOUR_POSTGRES_DSN"), schema_name="domain_kernel_tour")`.
Use database configuration for experimental PostgreSQL. The alpha transaction override
was retired. The SDK acquires and closes an operation session for each request.
Database errors include a recovery action and keep the connection URI private.

To run the dual-backend tests, set `DK_TEST_POSTGRES_DSN` to a disposable PostgreSQL connection
URI and run `pnpm test:integration`. The fixtures use an isolated temporary schema per scenario.
The required Notebook preview check uses a pinned PostgreSQL 18.6 instance.

### Optional formal reasoning

The reasoning example uses the original ROBOT 1.9.11 distribution with HermiT 1.4.5.456 and OWLAPI 4.5.29.
Install a Java 17 or newer JDK. Select its home explicitly with `JAVA_HOME` if the shell uses
a launcher or version-manager shim. From the repository root, provision the pinned sources
and engine before starting the kernel.

```sh
export DOMAIN_KERNEL_TOUR_ONTOLOGIES="$PWD/local/tour-originals"
uv run --locked --group notebook --extra ontology python -m examples.notebooks.originals \
  --directory "$DOMAIN_KERNEL_TOUR_ONTOLOGIES" --group ontologies --download

mkdir -p "$PWD/local/engines"
export DOMAIN_KERNEL_TOUR_ROBOT_JAR="$PWD/local/engines/robot-1.9.11.jar"
curl --fail --location --proto '=https' \
  https://github.com/ontodev/robot/releases/download/v1.9.11/robot.jar \
  -o "$DOMAIN_KERNEL_TOUR_ROBOT_JAR"
```

The host verifies the 82,708,624-byte JAR against
`53cd275c8e4c0dad1fc2c1c34174876795cd7d6b6926e1444adcbb0cb3c7ab26`
and captures the driver digest in the reported engine version. It passes validated named-class
operations from the selected graphs of an exact local closure into a process with a 384 MiB
Java heap. The SDK applies the requested time and input/output limits. The host reaps the
process on cancellation. Import inputs come exclusively from the verified local closure.

| Profile and semantics | Supported tasks and input |
| --- | --- |
| OWL 2 DL under OWL Direct semantics | Consistency, named-class classification, and entailment of a supplied query with logical axioms. Supported asserted axioms are named subclass, equivalence, disjointness, and named-individual class assertions with declared terms. |
| Other profile, semantics or RDF feature | Unsupported or incomplete with consistency and entailment left unknown where unestablished. |

The engine conformance suite compares a named-class specialization with the full pinned DPV AI Act vocabulary.
The focused question proves a transitive subclass entailment using the reviewed link and its
exact external class. The larger vocabulary exceeds the example adapter's fragment and reports
unsupported. Inference results are separate evidence and the reviewed assertions remain exact.
Configure `ReasoningModelValidator` explicitly when consistency, or consistency and satisfiability
of all named classes, must be established before preparation.

Run the engine examples from a checkout:

```sh
uv run --locked --group notebook --extra ontology pytest tests/integration/modeling/interchange/test_ontology_reasoning.py tests/integration/modeling/interchange/test_ontology_modules.py
```

### Optional locality module extraction

With the same pinned setup, the example adapter uses OWLAPI's syntactic STAR algorithm to extract a standalone
RDF/XML ontology from the reviewed recruitment hierarchy. The example adapter advertises OWL 2 DL
under OWL Direct semantics for the documented named-class fragment and for named-class seeds.
The result records the source closure digest, exact seeds, method, regime, limits, driver and
derived ontology identity. Its guarantee applies to entailments over the seed signature.

The conformance suite verifies the same subclass entailment in the reviewed scope and the extracted module.
Provider results that retain whole-source ontology imports explicitly identify those imports and
carry no standalone entailment guarantee. The engine conformance tests include an unrelated
hierarchy and verify that STAR removes it.

### Tabular resources

To profile the checked CSV derivative and resolve the original workbook cells through Docling, provision the exact ELI workbook from the acquisition manifest.

```sh
export DOMAIN_KERNEL_TOUR_TABULAR="$DOMAIN_KERNEL_TOUR_ORIGINALS"
uv run --locked --group notebook --extra documents python -m examples.notebooks.originals \
  --group tabular --directory "$DOMAIN_KERNEL_TOUR_TABULAR" --download
```

Use the provisioning command without `--download` to verify a file you already have.
Run `uv run --locked --extra documents pytest tests/integration/sources/test_tabular_sources.py`.

### S3 and SharePoint

The [adapter tests](../../tests/integration/sources/infrastructure/test_remote_adapters.py) run the installed adapters
with mocked AWS and Graph responses. Run the credentialed recipe with your own configured scope.

1. Place copies of the verified AI Act and supporting public originals in a dedicated S3 input
   prefix and a dedicated SharePoint folder. Keep their names and bytes from the acquisition
   manifest. Reserve a separate S3 prefix for SDK artifacts.
2. Give the S3 input role `s3:ListBucket` scoped to that prefix and read access to its objects.
   Enable versioning and grant `s3:GetObjectVersion` to test historical reads. The output role
   needs conditional `s3:PutObject` and exact reads in its own prefix for verification and recovery.
   [S3 listing](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html) · [S3 versions](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html) · [Conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)
3. Configure a tenant-specific Entra application and a reviewed Graph grant for the approved
   drive. Record its drive ID and folder item ID. Put the tenant, application ID and secret in
   the host environment under the names below. An explicitly selected Git-ignored `env_file`
   also works. [Entra client credentials](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow) · [Graph folder scope](https://learn.microsoft.com/en-us/graph/api/driveitem-list-children?view=graph-rest-1.0) · [Version downloads](https://learn.microsoft.com/en-us/graph/api/driveitemversion-get-contents?view=graph-rest-1.0)

```python
from domain_kernel import Client, ClientConfiguration, ClientIntegrations, DoclingParser
from domain_kernel.configuration import (
    AwsProfile,
    EntraClientSecret,
    Env,
    S3Reader,
    S3Store,
    SharePointReader,
    Storage,
)

cloud = Client(
    config=ClientConfiguration(
        base_dir=demo_workspace,
        readers=[
            S3Reader(
                name="aws-inputs",
                bucket="approved-inputs",
                prefix="recruitment-demo/",
                region="eu-central-1",
                credentials=AwsProfile(profile="recruitment-inputs"),
            ),
            SharePointReader(
                name="graph-inputs",
                drive_id=approved_drive_id,
                root_item_id=approved_folder_id,
                credentials=EntraClientSecret(
                    tenant_id=Env(env="DK_GRAPH_TENANT_ID"),
                    client_id=Env(env="DK_GRAPH_CLIENT_ID"),
                    client_secret=Env(env="DK_GRAPH_CLIENT_SECRET"),
                ),
            ),
        ],
        storage=Storage(
            artifact_store=S3Store(
                name="cloud-artifacts",
                bucket="approved-outputs",
                prefix="recruitment-demo/",
                region="eu-central-1",
                credentials=AwsProfile(profile="recruitment-outputs"),
            ),
        ),
    ),
    integrations=ClientIntegrations(format_parsers={"pdf": DoclingParser()}),
)
```

Use the same named workspace when reopening the recruitment publication for export. Use `PDF`
with a `ReaderLocation` and the manifest's `expected_hash` to inspect a single file from each
backend. Use `SourceFolder` with `recursive=True` for the approved folder. Compare the revision
digests with the local acquisition and inspect each recorded provider version and any per-source
failure. Export the exact saved release to `cloud-artifacts`, then repeat with the same export
idempotency key to verify recovery. Remotely stored originals and exports have a 64 MiB limit.
Clean up only the objects and version history created for this dedicated demo.

## Verify the walkthrough

The [coverage ledger](coverage.json) links the tour and specialist recipes to
tests for all 43 v1 capability IDs. See the [validation report](VALIDATION.md)
for the checks run against the mortgage notebook.

```sh
uv run --locked --group notebook jupytext --sync examples/notebooks/domain-kernel-tour.ipynb
uv run --locked --group notebook --extra documents --extra ontology python -m examples.notebooks._preview.validation --write-outputs --verify-resume
pnpm test:notebook
```

Keep each cell's ID and `tour_id` when editing the pair. Validation with no flags
checks the pair, pinned sources, and saved outputs. With `--write-outputs`,
validation runs the tutorial offline and saves the outputs in the notebook.
With `--verify-resume`, it runs a second kernel against the same SQLite workspace
and checks that discovery makes zero new provider attempts. A separate consumer
process verifies the exported files without opening the database.
