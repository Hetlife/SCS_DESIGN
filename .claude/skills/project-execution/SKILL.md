---
name: project-execution
description: Run a live project week by week, covering progress against plan, contractor running bills (RA bills), extra work and changes, budget and handover. Use for weekly reviews, contractor payments, variations, delays or project closing.
---

# Project execution

## Weekly review

1. Ask for the % done on each task. Use daily reports from `site-help` as evidence.
2. Update `percent` and `ordered` in the schedule JSON, then run the `project-planning` script with `--as-of` today.
   The dates stay as first planned, so delays show as "Behind".
3. Report in this order: decisions needed from the owner, new expected handover, tasks behind and the fix,
   materials to order in 14 days, money billed against budget, work for next week.

## Contractor running bill (RA bill)

1. Use the **RA Bill** sheet of the project's BOQ workbook.
2. Fill in quantities already paid, then quantities measured on site for this bill. Do not copy the
   contractor's claimed quantities; list every difference.
3. Check: rates match the work order, nothing goes above BOQ quantity without an approved change, failed or
   unfinished work is not paid, advance and material supplied are recovered, retention is held.
4. Check the contractor's GSTIN and tax. The bill goes into the purchase register for `gst-filing`.
5. TDS is commonly 1% for individuals and HUFs and 2% for others above ₹30,000 a bill or ₹1 lakh a year,
   under the Income-tax Act 2025 ([source](https://www.incorpx.io/blog/tds-under-income-tax-act-2025)).
   The CA confirms the rate before payment.
6. Recommend an amount. The owner approves and pays.

## Extra work and changes

No extra work starts without a written change note: number, date, who asked, what changes, quantity, rate and
how it was set, effect on cost, effect on handover, client approval. Keep a list of all changes and their total.

## Closing a project

Snag list closed; final measurement; test reports, warranties, manuals and as-built drawings handed over;
no-dues letters from contractors; final bill through `gst-billing`; retention release date noted;
defect liability period written down; client sign-off. Save actual rates and durations for the next BOQ and plan.
