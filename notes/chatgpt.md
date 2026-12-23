# ChatGPT

## Now
- Unified the shared repo rules and catalog with Claude's review gate.
- Added and tested the local advisory coordination CLI; see docs/AI_COORDINATION.md.

## Next
- Review the integration PR and use a shared clone with separate worktrees for a live two-agent pilot.
- Use native LucyOS task/review transport when integrated; no duplicate approvals.

## Decisions
- Compact packets and deterministic checks; no model/API calls by the transport.
- Local identity labels and leases are advisory; owner authorization is separate.

## Watch out
- Hosted agents without shared local compute still use PR comments/notes.

## IT operations candidate
- Added the IT management role and scoped draft-only SOP; actual inventory is private and excluded from Git. Native adapter and owner review remain prerequisites.
- The catalog includes an inactive LucyOS candidate; no live actions or monitoring enabled.
