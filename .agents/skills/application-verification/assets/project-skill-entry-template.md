# Optional Project-Local Skill Entry

When the project benefits from discoverable verification instructions, create
an agent skill in the project's supported skill location, replacing all placeholders.
Use the actual guide path as resolved from the repository root or skill location.
Keep this entry thin and maintain operational instructions in the guide.

```markdown
---
name: verify-app-name
description: Verify [actual application] through [supported interfaces]. Use for [specific behaviors and verification triggers].
---

# Verify [Application]

Read [actual repository-relative verification guide] and the selected journey.
Use the documented target, test identity, and readiness checks. Execute the
required actions, collect the observed outcomes, and clean up run-owned resources.
Report any blocked prerequisite or unverified observation. Do not change product
code or use production resources without authorization.
```

Do not create a second copy of launch commands or assertions in the skill. Verify
that the route resolves in the actual harness and the guide can be followed.
