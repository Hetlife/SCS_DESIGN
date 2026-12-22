---
name: project-planning
description: Plan an architecture, interior or construction project with stages, schedule, Gantt chart, critical path and material order dates. Use for project plans, timelines, schedules, or "when should we order".
---

# Project planning

1. Get the scope (BOQ if there is one), start date, any fixed handover date, weekly off and holidays.
2. List the tasks in site order. For each: who does it, working days, and what must finish first.
   Durations should come from the contractor or a past job. Mark your own estimates as estimates.
3. Give `order_lead_days` (calendar days) to anything that must be bought ahead: tiles, stone, modular
   furniture, lifts, windows, sanitary ware, AC units, lights.
4. Copy `examples/schedule.json`, fill it in, and run:
   ```
   python .claude/skills/project-planning/scripts/build_schedule.py spec.json schedule.xlsx
   ```
5. If it finishes after the required date, shorten critical tasks or overlap work, and say what that risks.
6. Reply with the finish date, critical tasks and what to order first. Keep the JSON: `project-execution`
   updates it each week.

## Order that must not change

- Concealed pipes pressure-tested before plaster or tiles.
- Waterproofing ponding-tested and signed off before tiles.
- Ceiling closed only after electrical, AC and fire lines above it are checked.
- Site dimensions measured after plaster and flooring, before furniture is made.
- Approvals in hand before the work they cover. Local building rules differ by authority, so confirm the
  approval list for the exact city; do not assume.

## Design stages

Brief and site survey, concept, design development, approval drawings, tender drawings and BOQ, working
drawings, site supervision, handover. Record the client's written approval at the end of each stage; it is
also the usual point to raise a bill.
