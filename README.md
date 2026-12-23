# SCS Design

Skills and agents that help run our architecture, interior design and real estate work.

Open this repo in Claude Code and ask in normal words. Claude picks the right skill.

| Ask for | Example | Skill | You get |
|---|---|---|---|
| Quotation, GST invoice, credit note | "Make a bill for stage 2 of the Ahmedabad house, ₹1,50,000" | `gst-billing` | PDF, and an entry in the sales register |
| Any company document | "Make a work order for the tile contractor" | `company-documents` | PDF: letters, proposals, agreements, orders, minutes, receipts, handover, HR letters |
| Slides | "Make a concept presentation for the lake house from these renders" | `presentations` | Editable PowerPoint that also opens in Google Slides |
| The company standard | "Print our standard for the team" | `design-language` | One set of rules for A4 documents and slides, also as a PDF |
| GST return | "Prepare December GST" | `gst-filing` | Excel with GSTR-1 and GSTR-3B figures, credit and tax to pay |
| BOQ or estimate | "Make a BOQ from this drawing" | `boq` | Excel with measurements, BOQ, summary and contractor bill sheet |
| Site help | "Turn these site notes into a daily report" | `site-help` | Reports, checklists, snag lists, material requests |
| Project plan | "Plan this interior job from 4 January" | `project-planning` | Excel schedule with Gantt chart and order dates |
| Running a project | "Check this contractor bill" | `project-execution` | Weekly review, bill check, change notes, handover list |

Five agents use these skills: `accounts-manager`, `document-manager`, `quantity-surveyor`, `site-engineer` and `project-manager`.

## First-time setup

1. Copy `company/profile.example.json` to `company/profile.json` and fill in the company details.
   Add `header_image_path` (letterhead strip) or `logo_path`, and `stamp_path`. Paths start from the profile's folder.
2. Run `pip install -r requirements.txt`.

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
| New role in the team | Add one agent file that lists the skills it uses |

Tests run on every pull request. They check the tax maths, every document template, and that each new skill and agent is set up correctly.

## Keep private data out

Client details, GSTINs, bank details, bills and rates do not belong in this repo. Git ignores the folders
meant for them: `company/` (except the example), `registers/`, `projects/` and `output/`.

## What stays with you

Claude prepares the work. You or your CA check it, then send bills, file returns on the GST portal and make
payments. Structural decisions stay with the structural engineer.

## Portable company operations package

Claude Code still uses the original skills and agents under `.claude/`. Other assistants read `AGENTS.md` and resolve the same skills through a versioned catalog, rather than keeping copies.

```text
.claude/                 Original canonical skills, scripts, templates and agents
catalog/skills.json      Stable capability IDs + adapter contracts
automations/workflows.json  Disabled workflow recipes
scs_design/              Stdlib-only catalog validation, export and dry-run planner
docs/                    LucyOS integration and expansion roadmap
tests/                   Existing builders plus portability regression tests
```

Run `python -m scs_design list` to discover capabilities and automation recipes and `python -m scs_design validate` to check the package. See [LucyOS integration](docs/LUCYOS_INTEGRATION.md) for the exact disabled-candidate import and safe pilot sequence, and [roadmap](docs/ROADMAP.md) for future modules. No workflow is scheduled, executed or activated automatically by these metadata commands.
