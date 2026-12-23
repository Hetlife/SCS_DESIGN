# SCS Design: skills and agents

Home for the skills (`.claude/skills/`) and agents (`.claude/agents/`) of an Indian architecture, interior
design and real estate firm. The people using them are not programmers, so explain results in plain language.

## Rules

- **No private data in git**: no client names, GSTINs, bank details, invoices, rates or drawings.
  `company/profile.json`, `registers/`, `projects/` and `output/` are ignored for this reason. In a cloud
  session those folders are temporary, so keep the real files in the project's shared files and pass their paths.
- Prepare, never send, file or pay. The owner approves invoices, returns, orders and payments.
- Never invent a GSTIN, rate, quantity, amount or test result. Ask, or mark it missing.
- Tax rules change. Before relying on a rate or due date, look at the "checked" date in the skill; if it is over
  three months old, check again and update it with the source.
- Everything the company sends follows the `design-language` skill. Scripts take colours and layout from it; do not set
  their own.
- Amounts in ₹ with Indian commas. Dates as DD-MM-YYYY for people and YYYY-MM-DD in data files.

## Working here

- Install: `pip install -r requirements.txt`. Test: `python -m unittest discover tests`.
- New skill: `.claude/skills/<name>/SKILL.md` with `name` and `description`, plus `scripts/`, `references/` and
  `examples/` only if needed. Add it to the table in `README.md`.
- New agent: `.claude/agents/<name>.md`, listing the skills it uses.
- Examples use made-up data only.

## Portable catalog and LucyOS

See `AGENTS.md` for shared project guidance, `catalog/skills.json` for stable capability IDs and `docs/LUCYOS_INTEGRATION.md` for the disabled-candidate import. Keep all skills in their original paths; update catalog metadata alongside new skills and run the package validation. LucyOS controls schedules, worker permissions, company scope, approvals, audit and state. Existing manual script instructions are not automatic execution authority.
