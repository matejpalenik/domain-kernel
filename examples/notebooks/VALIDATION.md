# Mortgage ontology tutorial verification

The [coverage ledger](coverage.json) records the source digests, expected cell
outputs, and supporting checks for all 43 v1 capability IDs. The
[source manifest](fixtures/sources.json) names the two CFPB sample editions and
locates the comparison figures on the forms.

## PDF capture and discovery

The tutorial checks the original PDF digests, parses the selected pages with
Docling, and reads the retained passages through a fresh SQLite client.
Scripted responses use evidence supplied by the SDK in each request. The
reviewer corrects the meaning of cash to close, adds typed fields through a
review plan, and confirms the source mappings against the updated definitions.

The published versions preserve the same concepts for reuse. The final
comparison shows closing costs increasing from $8,054.00 to $9,712.10 while
cash to close falls from $16,054.00 to $14,147.26. The closing disclosure's
calculation table identifies the payments and credits behind the difference.

## Restart and handoff

The verification runner executes the notebook in a fresh kernel with external
connections blocked. A second kernel runs every cell against the same
workspace, makes zero new discovery calls, and recovers the same runs, attributed
review decisions, publications, and export digests.

A separate process verifies the four delivered files with SQLite and
network access blocked. It reopens the bundle, checks the ontology
relationships and PDF citations, parses the RDF and SHACL graphs, and
checks the JSON Schema. In the notebook, both validation formats accept a
complete record and reject one missing cash to close.

## Frontends and live discovery

The browser checks run the tutorial in JupyterLab and Notebook 7. The release
check runs the extracted tour against the built wheel.

The own-document section uses a live gateway when you supply its model and key.
The workflow checks use scripted discovery. A timed newcomer session and a live
provider run of the starter are pending.
