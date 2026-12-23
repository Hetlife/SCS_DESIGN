---
name: gst-filing
description: Prepare monthly or quarterly GST return working papers (GSTR-1, GSTR-3B), check input credit against GSTR-2B, and work out due dates and tax to pay. Use for GST filing, returns, ITC, or "how much GST do we owe".
---

# GST filing

Prepares the figures. **It does not file.** The owner or CA checks them, files on gst.gov.in with their
own OTP or signature, and pays. Never ask for portal passwords or OTPs.

1. Confirm the period, and whether the firm files monthly or quarterly (QRMP).
2. Sales come from the register that `gst-billing` writes. Ask if any invoice was made elsewhere.
3. Purchases go in a CSV with the columns in `examples/purchases.csv`, dates as `YYYY-MM-DD`.
   Mark `in_gstr2b` by checking each bill against the GSTR-2B downloaded from the portal (ready on the 14th).
   Mark `itc_eligible` as `no` for blocked items: food, personal expenses, most cars, and construction of
   our own building. If unsure, mark `no` and list it for the CA.
4. Ask for the opening balance in the electronic credit ledger.
5. Run:
   ```
   python .claude/skills/gst-filing/scripts/prepare_return.py \
     --sales registers/invoices.csv --purchases registers/purchases.csv \
     --from 2026-12 --out return.xlsx --home-state 24 \
     --credit-igst 0 --credit-cgst 0 --credit-sgst 0
   ```
   For a quarter add `--to` with its last month. Run it once for each GSTIN, with that GSTIN's registers and state.
   Limits that the law may change are in `config.json`.
6. Go through the "Check these" sheet with the person. Reply with tax on sales, credit used, cash to pay,
   due dates and open items. The file passes `approval-gate` before it goes to the CA.

## Not covered: raise with the CA

Advances received without an invoice, flat sales at 1% or 5%, credit reversals (rules 37, 42, 43), exports,
amendments to earlier periods, interest and late fees.

## Due dates (checked 22 December 2026)

| Return | Monthly | Quarterly (QRMP, turnover up to ₹5 crore) |
|---|---|---|
| GSTR-1 | 11th of next month | 13th after the quarter |
| GSTR-3B | 20th of next month | 22nd or 24th by state (Gujarat: 22nd) |
| Tax payment | with GSTR-3B | 25th of next month for months 1 and 2 (PMT-06) |
| Annual GSTR-9 | 31 December after the year ends | same |

Late filing costs ₹50 a day (₹20 for a nil return), capped by turnover, plus 18% yearly interest on unpaid
tax. A return cannot be filed more than three years after its due date.
[Source: dates](https://figurewise.in/blog/gst-return-due-dates),
[late fees](https://www.taxaj.com/learn/gst-late-fee-for-gstr-3b-and-gstr-1/).

**Coming:** the 57th GST Council (8 October 2026) proposed locking GSTR-3B figures from the April 2027
return, so corrections would have to be made in GSTR-1 and the invoice system first. It was a draft when
checked ([status](https://www.pgtandassociates.com/post/57th-gst-council-meeting-8-october-2026-highlights)).
