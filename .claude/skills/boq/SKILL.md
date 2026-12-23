---
name: boq
description: Create a bill of quantities (BOQ), quantity take-off, cost estimate or running account (RA) bill sheet in Excel for construction and interior work. Use for BOQ, estimate, quantity, rate or contractor bill requests.
---

# BOQ creation

1. Read `references/measurement-rules.md`.
2. Get the drawings, specification, location and scope. Confirm the scale or written dimensions. Use written
   dimensions, never measure off an image. If a dimension is missing, ask or list it as an assumption.
3. Take off room by room. Every quantity needs a measurement line naming its location, so anyone can check it.
   Record openings with `"deduct": true`.
4. Rates come from the person's rate list, a vendor quote or the current state schedule of rates. Write which
   one in `rate_source`. **Never make up a rate**: leave `rate` out and the workbook marks it RATE NEEDED.
5. Copy `examples/boq.json`, fill it in, and run:
   ```
   python .claude/skills/boq/scripts/build_boq.py spec.json boq.xlsx
   ```
6. Check: floor area against the area statement, cost per sqft against a similar past job, and the
   "commonly missed" list. Open the file in Excel or LibreOffice so that the formulas calculate.
7. Give the grand total, the assumptions, what is not included and any missing rates.

The **RA Bill** sheet is for contractor running bills: enter the previous and this-bill quantities, and it
works out the amount and flags anything above the BOQ quantity. See `project-execution`.

A BOQ is an internal estimate until it passes `approval-gate`. To send a price to a client, use `gst-billing`
to make a quotation.
