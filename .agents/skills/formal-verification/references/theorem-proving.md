# Theorem Proving

## FV-010 — Deductive Verification and Proof Integrity

**Applicability:** Machine-checked mathematical proofs or deductive
verification of program properties.

### Requirements

- The theorem MUST express the intended property with the required
  quantification, domain, assumptions, and conclusion. Review the formal
  statement independently of the proof.
- Select a proof method appropriate to the property. For recursive
  structures, loops, or unbounded executions, establish the relevant
  induction, preservation, and termination obligations when required.
- The claimed proof MUST be checked using the project's supported proof
  checker or verifier. Record the exact declaration or obligation and the
  toolchain used.
- Inspect direct and transitive proof dependencies for admitted goals,
  custom axioms, unchecked computation, trusted foreign code, and other
  assumptions outside the intended trust boundary.
- A proof with unresolved or admitted obligations MUST NOT be reported
  as established. A proof relying on additional axioms or trusted
  computation MUST identify those dependencies and limit its claim to
  the resulting trust boundary.
- Distinguish a theorem about a mathematical model from a theorem about
  the implementation. Apply FV-005 and FV-006 to implementation claims.

### Lean 4

Use the existing `lean-toolchain`, dependency manifest, and build commands
for a Lean project. For a standalone example, select and record a supported
Lean version. Do not change the project's toolchain merely to make a proof
pass.

Use a normal project build or direct Lean invocation, as appropriate, and
inspect the diagnostics for the target declaration. In a Lake project,
commands such as `lake build` and `lake env lean File.lean` are available;
use the actual target and paths defined by the project. Audit the theorem's
transitive axiom dependencies with:

```lean
#print axioms theoremName
```

Replace `theoremName` with the actual declaration. In Lean, `sorryAx`
indicates an admitted obligation. Additional axioms or native-computation
dependencies require explicit assessment. The standard logical axioms
`propext`, `Classical.choice`, and `Quot.sound` may be permitted by the
project's trust policy. A clean axiom report does not establish that the
formal theorem matches the intended requirement or the production code.

### Verification

Check the theorem statement, admissibility of its premises, proof-checker
result, and transitive trust dependencies. Where practical, use a small
countermodel or deliberately defective definition to show that the intended
property is substantive. Do not demand that every logically valid theorem
be made false by arbitrary mutation. Record the negative control or other
evidence that establishes its relevance according to FV-011.

### References

- [Lean Language Reference, Validating a Lean Proof](https://lean-lang.org/doc/reference/latest/ValidatingProofs/) — theorem and axiom audit; informative, use the reference for the selected version.
- [Lean Language Reference, Axioms](https://lean-lang.org/doc/reference/latest/Axioms/) — transitive axiom inspection.
- [Lean Language Reference, Lake](https://lean-lang.org/doc/reference/latest/Build-Tools-and-Distribution/Lake/) — build and toolchain guidance.
