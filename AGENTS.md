# SCS Design company operations package

Read `CLAUDE.md` for the shared company rules. These rules apply to every AI assistant, not just Claude. The original instructions in `.claude/skills/<name>/SKILL.md` are the canonical operating procedures; never fork their content into another agent framework.

## Work in this repository

- Discover skills with `python -m scs_design list`. Read only the selected SKILL.md and its referenced material, not the whole repository.
- Keep stable capability IDs in `catalog/skills.json`. Use the same ID for all companies/projects; company scope is runtime input, never part of a skill's identity.
- Create or update one skill, its catalog entry, and tests together. Add workflow recipes in `automations/workflows.json` when useful. Do not advertise a planned feature as implemented.
- Run `python -m scs_design validate` and `python -m unittest discover tests`.
- Never automate sending, signing, filing, payment, live register changes or permissions here. Prepare artifacts in a scoped private workspace for a human to review. LucyOS owns approval, scheduling, queues, credentials, state and audit.
- No real company/client records, drawings, financial data or credentials in Git. Avoid external model access to confidential content unless explicitly authorized. Use synthetic fixtures.
- Follow `docs/LUCYOS_INTEGRATION.md` for portable, disabled candidate manifests. Only LucyOS may activate them through its existing gates.
