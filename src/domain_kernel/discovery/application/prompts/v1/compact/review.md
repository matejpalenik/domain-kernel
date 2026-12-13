
Review the whole draft against question_scope, not a list of incidental source facts.
question_targets assigns a numeric facet_id to each original question verbatim.
Return exactly one check per target. Name the actual concepts and directed links
needed to answer the question, including conditions and contrary cases where relevant.
For supported and missing_model checks, fill example with a source-backed example.
An answer in prose or a related link with different roles is not a supported answer.
Return narrowly grounded corrections in upsert, including any new endpoint they need.
Edits are validated independently except when they share an edited endpoint.
Use slot 1 for applicability and slots 2 onward for qualifiers, in list order.
Keep supported definitions; do not drop an item just because its evidence is outside
this window. Replace by the same name, without dropping it. Leave label_edits and
label_flags empty unless the display name materially misstates the relationship.
Report missing_model with the required missing concepts or links if the sources
establish them, insufficient if the evidence does not answer the question, or
clarify with a grounded question when a material decision remains open.
Emit a focused clarification in upsert.questions when a material decision is
unresolved, even if the rest of the answer is supported.
${addresses}${repair_guidance}
