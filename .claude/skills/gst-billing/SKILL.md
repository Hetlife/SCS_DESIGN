---
name: gst-billing
description: Create GST quotations, tax invoices and credit notes as PDFs for architecture, interior and construction work. Use for any bill, invoice, quote, estimate letter or credit note, even if GST is not mentioned.
---

# GST billing

Makes the PDF and records each invoice in the sales register, which `gst-filing` uses.

1. Read `references/gst-rules.md`.
2. Collect: document type, client name and address, client GSTIN (if registered), project name, site
   address and **the state the property is in**, line items (description, quantity, rate), and the next
   serial number. Look up the last number in the register and propose the next one.
3. Copy the closest file in `examples/` and fill it in. Never invent a GSTIN, rate or amount.
4. Run:
   ```
   python .claude/skills/gst-billing/scripts/build_bill.py spec.json out.pdf \
     --profile company/profile.json --register registers/invoices.csv
   ```
   Without a company profile, use `--profile company/profile.example.json --sample` and leave out
   `--register`. The PDF is stamped SAMPLE and must not be sent to a client.
5. Render the PDF to an image and look at it. Check the totals, amount in words and ₹ signs.
6. Give the person the PDF with the taxable value, tax and total. Before it is sent, it passes `approval-gate`.

Each GSTIN has its own profile and its own register. If the firm has more than one, ask which one is billing.
Allowed GST rates are in `config.json`; when a rate changes, update it there with the `checked` date.

For an advance already paid, add `amount_received`; the bill then shows the balance due.

To cancel or reduce an invoice after its return is filed, make a `credit_note` with
`against: {"number": ..., "date": ...}`. Before filing, correct it with `--replace`.
