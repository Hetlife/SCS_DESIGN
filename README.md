# SCS Design

Skills and agents that help run our architecture, interior design and real estate work.

Open this repo in Claude Code or Codex/ChatGPT and ask in normal words. Assistants use the same skill source.

| Ask for | Example | Skill | You get |
|---|---|---|---|
| Quotation, GST invoice, credit note | "Make a bill for stage 2 of the Ahmedabad house, ₹1,50,000" | `gst-billing` | PDF, and an entry in the sales register |
| Any company document | "Make a work order for the tile contractor" | `company-documents` | PDF: letters, proposals, agreements, orders, minutes, receipts, handover, HR letters |
| Slides | "Make a concept presentation for the lake house from these renders" | `presentations` | Editable PowerPoint that also opens in Google Slides |
| Final check | "Check this report before I send it" | `approval-gate` | A list of mistakes and doubts, then your approval on record |
| Changes to this repo | "Add a skill for tenders" | `repo-work` | A tested change that any AI can continue |
| The company standard | "Print our standard for the team" | `design-language` | One set of rules for A4 documents and slides, also as a PDF |
| GST return | "Prepare December GST" | `gst-filing` | Excel with GSTR-1 and GSTR-3B figures, credit and tax to pay |
| BOQ or estimate | "Make a BOQ from this drawing" | `boq` | Excel with measurements, BOQ, summary and contractor bill sheet |
| Site help | "Turn these site notes into a daily report" | `site-help` | Reports, checklists, snag lists, material requests |
| Project plan | "Plan this interior job from 4 January" | `project-planning` | Excel schedule with Gantt chart and order dates |
| Running a project | "Check this contractor bill" | `project-execution` | Weekly review, bill check, change notes, handover list |
| IT infrastructure | "What is the safest next step for this device incident?" | `it-operations` | Private asset, warranty, incident and backup review with safe next steps |
| Social media | "Plan next month's posts and the shoot list" | `social-media` | Excel for the media team: calendar, scripts, captions, shoots, results, and what blocks each post |

Eight agents use these skills: `accounts-manager`, `document-manager`, `quantity-surveyor`, `site-engineer`, `project-manager`, `repo-maintainer`, `it-manager` and `social-media-manager`.

## First-time setup

1. Copy `company/profile.example.json` to `company/profile.json` and fill in the company details.
   Add `header_image_path` (letterhead strip) or `logo_path`, and `stamp_path`. Paths start from the profile's folder.
2. Run `pip install -r requirements.txt` and `git config core.hooksPath .githooks`.
3. Put client and company names that must never reach GitHub in `company/private-words.txt`, one on each line.

## One gate for every file

Every bill, report, document and slide deck passes the same steps, whichever AI made it:

1. **Draft:** the file is made, and each amount and claim gets a source.
2. **Checked:** a script and a second AI look for mistakes, unsupported claims and machine-like wording.
3. **Approved:** you say yes to that exact file. If it changes later, it needs a new check and a new yes.

The steps are in [gate/README.md](gate/README.md). When LucyOS manages work, its native approvals replace standalone authorization; the gate supplies review evidence.

## Running through LucyOS

Project schedules and BOQs can run as LucyOS jobs: LucyOS makes the file, holds it for an AI check, asks for your yes and
marks it ready to send. See [docs/LUCYOS_AUTOMATION.md](docs/LUCYOS_AUTOMATION.md).

## Several AIs, one repo

[AGENTS.md](AGENTS.md) is the one file every AI reads first. Each AI keeps short working notes in [notes/](notes/README.md),
so the next session can continue. GitHub writes the session log by itself after every push. A check for client data and
passwords runs before each commit and on every pull request.

## As the business grows

| Change | What to do |
|---|---|
| New company, or GST registration in another state | Add another profile, such as `company/mumbai.json`, and a register folder, such as `registers/mumbai/`. Each GSTIN keeps its own invoice numbers and return |
| GST rate or limit changes | Edit `config.json` in `gst-billing` or `gst-filing`, and update its `checked` date |
| Turnover crosses ₹5 crore | Set `e_invoice_required` to `true` in the profile |
| New type of document | Add one template file in `company-documents/templates/` |
| New logo colours, font size or margins | Edit `tokens.json` in `design-language` and raise its version. Every bill, document, slide deck and Excel file follows |
| New type of slide | Add one layout in `presentations` |
| New kind of work, such as tenders, leases or payroll | Add one skill folder. Existing skills do not change |
| Another AI or system joins | It reads `AGENTS.md` and uses the same gate. Gate records are plain JSON files |
| New wording to stop, or a new question to ask | Edit `style.json` or `checklist.json` in `gate/` |
| Posting limits or advertising rules change | Edit `config.json` or `references/posting-rules.md` in `social-media`, and update the `checked` date |
| New role in the team | Add one agent file that lists the skills it uses |

Tests run on every pull request. They check the tax maths, every document template, and that each new skill and agent is set up correctly.

## Keep private data out

Client details, GSTINs, bank details, bills and rates do not belong in this repo. Git ignores the folders
meant for them: `company/` (except the example), `registers/`, `projects/`, `output/` and `outbox/`.

## What stays with you

Your AI assistants prepare the work. You or your CA check it, then send bills, file returns on the GST portal and make
payments. Structural decisions stay with the structural engineer.

## Portable company operations package

Claude Code still uses the original skills and agents under `.claude/`. Other assistants read `AGENTS.md` and resolve the same skills through a versioned catalog, rather than keeping copies.

```text
.claude/                 Original canonical skills, scripts, templates and agents
catalog/skills.json      Stable capability IDs + adapter contracts
automations/workflows.json  Disabled workflow recipes
scs_design/              Catalog, export, dry-run planner and local coordination CLI
docs/                    LucyOS integration and expansion roadmap
tests/                   Existing builders plus portability regression tests
```

Run `python -m scs_design list` to discover capabilities and automation recipes and `python -m scs_design validate` to check the package. See [LucyOS integration](docs/LUCYOS_INTEGRATION.md) for the exact disabled-candidate import and safe pilot sequence, and [roadmap](docs/ROADMAP.md) for future modules. No workflow is scheduled, executed or activated automatically by these metadata commands.

## Local AI coordination

Use the same compute and separate worktrees of one Git clone. Run `python -m scs_design.coord --help` and see [AI coordination](docs/AI_COORDINATION.md). The mailbox delivers compact task messages and advisory leases locally; it makes no model/API calls and never executes messages. Remote ChatGPT/Claude sessions without that shared compute still use PRs and notes. Once LucyOS orchestrates work, use its canonical task/lease/review and approval services rather than this standalone mailbox.
