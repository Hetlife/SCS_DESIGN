# GST rules used for billing

Checked 22 December 2026. Rates and rules change; re-check anything marked "verify" and confirm
unusual cases with the CA.

## Which tax

Design, supervision, interior and construction services are tied to a property, so the place of
supply is **the state where the property is**, whatever state the client is in
([IGST Act s.12(3)](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/acts/2017_IGST_Act/active/chapterv/section12_v1.00.html)).

| Property is in | Charge |
|---|---|
| Same state as our GSTIN | CGST + SGST, half each |
| Any other state | IGST, full rate |

Example: a Gujarat firm designing a Mumbai office for an Ahmedabad client charges IGST.
Work not tied to a property (for example a general training session) follows the client's state:
set `property_related` to `false`.

## Usual codes and rates

| Work | SAC | Rate |
|---|---|---|
| Architectural design, drawings, supervision | 998322 | 18% |
| Interior design consultancy, no material | 9983 | 18% |
| Turnkey interiors or construction with material | 9954 | 18% |
| Property brokerage or commission | 9972 | 18% |

Delivery, unloading, site visits and design work sold with a job normally carry the same GST as the job
(composite supply, CGST Act s.8). Use 0% only when the CA has confirmed an exemption. Goods installed at a site,
such as prefab cabins, are supplied where they are installed (IGST Act s.10).

A discount goes on the line (`discount`), so tax is charged on the reduced price. Do not take it off after tax.

Do not split one turnkey job into separate "design" and "goods" bills to get another rate.

### Sale of under-construction flats: not supported by the builder

Effective rates are 1% for affordable homes (carpet area up to 60 sqm in metros or 90 sqm elsewhere,
and price up to ₹45 lakh) and 5% for other homes, both without input credit. Sales where the full
price is received after completion or first occupation carry no GST
([Taxmann](https://www.taxmann.com/post/blog/gst-on-real-estate/)). Land value, the 80%
registered-purchase rule and reverse charge on cement all apply, so take these to the CA.

## What a tax invoice must show

[CGST Rule 46](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter6/rule46_v1.00.html):
our name, address and GSTIN; a serial number of at most 16 characters, unique in the financial year;
date; client name, address and GSTIN if registered; SAC/HSN; description; taxable value; rate and
amount of each tax; place of supply; whether reverse charge applies; signature.
The builder fills all of these.

- SAC digits: 4 on B2B bills up to ₹5 crore turnover, 6 on every bill above it.
- A registered client can claim input credit only if their GSTIN is on the bill.
- Issue the invoice within 30 days of the service. For stage-wise contracts, bill at each stage.
- GST on services is due on advances too. When an advance arrives before the invoice, tell the CA or
  raise the stage invoice in the same month.

## E-invoicing

Required on B2B bills once turnover crossed ₹5 crore in any year since 2017-18. From ₹10 crore,
the invoice must reach the portal within 30 days
([TaxGuru](https://taxguru.in/goods-and-service-tax/gst-invoice-october-2026-rs-5-crore-coverage-30-day-irn-reporting-rule.html)).
Set `e_invoice_required` to `true` in the company profile. The builder then marks B2B bills DRAFT
and keeps them out of the register until an `irn` is added. It does not print the signed QR code,
so send the client the portal's copy.
