# Issue tracker: GitHub

Issues, specs, and tickets live in `matejpalenik/domain-kernel`. Use `gh` with
`GH_REPO=matejpalenik/domain-kernel` set so commands target this repo. Confirm
the target with `gh repo view --json nameWithOwner` before the first write.
Only publish or modify issues with user authorization.

Use the registered GitHub issue at the reviewed revision as the authoritative
source for the requirements it states. Keep historical handover IDs for
traceability. Follow a referenced source when the issue delegates a decision
to it. Flag unresolved conflicts and missing decisions.

For implementation issues, apply the [GitHub Issue Engineering Standard](../../.agents/skills/github-issue-engineering-standards/SKILL.md).
Start with the [issue body](../../.agents/skills/github-issue-engineering-standards/assets/issue-template.md).
Open with `## Business context and expected behavior` before any visible metadata.
Include a concrete, real-world example a new engineer can follow. Use a
logistics company by default.
Use the [readiness rubric](../../.agents/skills/github-issue-engineering-standards/references/issue-readiness-rubric.md)
to rate an issue out of 10 and identify holds. A review does not change its labels.

- Read: `gh issue view <number> --json number,title,body,labels,comments`.
- List: `gh issue list --state open`, with `--label` as needed.
- Publish: `gh issue create --title "..." --body-file <draft>`.
- Update: use `gh issue comment`, `gh issue edit --add-label` or
  `--remove-label`, and `gh issue close`. Give the reason before closing.

## Parent links and blockers

Prefer native GitHub sub-issues and dependencies. In the paths below,
`REPO` is `matejpalenik/domain-kernel`; get an issue's numeric database ID
with `gh api repos/REPO/issues/NUMBER --jq .id`.

- Attach a child: `gh api -X POST repos/REPO/issues/PARENT/sub_issues -F sub_issue_id=CHILD_ID`.
- Add a blocker: `gh api -X POST repos/REPO/issues/CHILD/dependencies/blocked_by -F issue_id=BLOCKER_ID`.
- List open blockers: `gh api --paginate repos/REPO/issues/CHILD/dependencies/blocked_by --jq '.[] | select(.state == "open") | .number'`.
- If native links are unavailable, put `Part of #N` or `Blocked by: #N`
  immediately after the opening explanation. Check that every blocker is
  closed and its required capability is available before marking an issue
  `ready-for-agent`. Apply ISS-010 through ISS-012 for readiness and authority.

## Triage

Use [triage labels](triage-labels.md) on issues. Keep pull requests focused on
reviewing changes. Record new work in issues when authorized.
