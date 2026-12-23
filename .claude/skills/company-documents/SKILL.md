---
name: company-documents
description: Make company documents as PDFs in the house design, such as letters, proposals, agreements, work orders, purchase orders, change orders, minutes, site reports, transmittals, receipts, reminders, handover, offer and experience letters, and NDAs. For GST bills and quotations use gst-billing.
---

# Company documents

| Work | Templates |
|---|---|
| Clients | `fee-proposal`, `design-agreement`, `payment-receipt`, `payment-reminder`, `handover-certificate` |
| Contractors and suppliers | `work-order`, `purchase-order`, `change-order` |
| Site and drawings | `meeting-minutes`, `site-visit-report`, `drawing-transmittal` |
| Team | `offer-letter`, `experience-letter` |
| General | `letter`, `nda` |

1. Pick the template. See what it needs:
   ```
   python .claude/skills/company-documents/scripts/build_document.py --fields work-order
   ```
2. Fill a JSON spec (see `examples/`). Take facts from the person's messages and files. Ask for missing required
   fields together, in one message. Never invent a term, amount, date or name. Optional lines you leave out disappear.
3. Build it:
   ```
   python .claude/skills/company-documents/scripts/build_document.py spec.json out.pdf --profile company/profile.json
   ```
4. Render the PDF to images and read every page. Follow the wording rules in `design-language`.
5. Give the person the PDF and say what they still need to check. Before it is sent or signed,
   it passes `approval-gate`.

`design-agreement`, `nda` and `offer-letter` are starting points, not legal advice. They carry a DRAFT mark until
someone qualified has read them; then build with `--final`.

Sale deeds, RERA papers, rent agreements and partnership deeds are not here on purpose. A lawyer should draft them.

## Adding a document type

Add one JSON file to `templates/`; the script finds it by itself. Copy the closest template. List each field with its
meaning under `required` or `optional`. Text can use `{field}`, a list uses `"@field"`, and tables name their columns.
Then run the tests, which check every template. Add its name to the table above.

The PDF font prints English letters and ₹ only. For Gujarati or Hindi, make a Word file and follow `design-language`.
