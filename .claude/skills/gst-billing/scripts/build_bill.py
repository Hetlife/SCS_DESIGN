#!/usr/bin/env python3
"""Build a GST quotation, tax invoice or credit note as a PDF.

Usage:
  python build_bill.py SPEC.json OUT.pdf --profile company/profile.json [--register invoices.csv]

--register   CSV that every tax invoice and credit note is recorded in. The
             gst-filing skill reads it. Required unless --sample is given.
--replace    Reissue a number that is already in the register (corrects it).
--sample     Allow placeholder company details; stamps SAMPLE on the PDF.
"""
import argparse
import csv
import json
import os
import re
import sys
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "design-language" / "scripts"))
from house import Page, indian, money, rupees_in_words  # noqa: E402

STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
}
# Union territories without a legislature charge UTGST in place of SGST.
UTGST_CODES = {"04", "26", "31", "35", "38"}
TITLES = {"quotation": "QUOTATION", "tax_invoice": "TAX INVOICE", "credit_note": "CREDIT NOTE"}
CONFIG = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))
RATES = {Decimal(r) for r in CONFIG["allowed_gst_rates"]}
REGISTER_FIELDS = [
    "seller_gstin", "doc_type", "number", "date", "client", "client_gstin", "place_of_supply", "sac", "description",
    "qty", "unit", "gst_rate", "taxable", "cgst", "sgst", "igst", "doc_total",
    "against_number", "against_date",
]


class SpecError(Exception):
    pass


def gstin_ok(gstin):
    """Check format and the check digit."""
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", gstin or ""):
        return False
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    for i, ch in enumerate(gstin[:14]):
        product = chars.index(ch) * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return gstin[14] == chars[(36 - total % 36) % 36]


def financial_year(d):
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def state_code(value, label):
    code = str(value or "").zfill(2)
    if code not in STATES:
        raise SpecError(f"{label} is missing or not a GST state code: {value!r}")
    return code


def calculate(spec, profile):
    """Validate the spec and return all figures. Raises SpecError with a plain message."""
    kind = spec.get("doc_type")
    if kind not in TITLES:
        raise SpecError(f"doc_type must be one of {', '.join(TITLES)}")
    number = spec.get("number", "")
    if not re.fullmatch(r"[A-Za-z0-9/-]{1,16}", number):
        raise SpecError("number must be 1-16 characters using only letters, digits, '/' and '-' (Rule 46)")
    issued = date.fromisoformat(spec["date"])

    client = spec["client"]
    gstin = client.get("gstin", "").strip().upper()
    if gstin and not gstin_ok(gstin):
        raise SpecError(f"client GSTIN {gstin} fails the format or check-digit test; re-read it from their certificate")
    if not client.get("name") or not client.get("address"):
        raise SpecError("client name and address are required")

    seller = state_code(profile.get("state_code"), "company state_code")
    # IGST Act s.12(3): design, construction and other services tied to a property are
    # supplied where the property is, not where the client is.
    if spec.get("property_related", True):
        place = state_code(spec.get("project", {}).get("state_code"),
                           "project.state_code (the state where the property is)")
    else:
        place = state_code(client.get("state_code") or gstin[:2], "client.state_code")

    if kind == "credit_note" and not (spec.get("against", {}).get("number") and spec["against"].get("date")):
        raise SpecError("a credit note needs against.number and against.date of the original invoice")

    intra = seller == place
    items = []
    for n, item in enumerate(spec.get("items") or [], 1):
        rate = Decimal(str(item["gst_rate"]))
        if rate not in RATES:
            raise SpecError(f"item {n}: GST rate {rate}% is not in config.json. "
                            "Flat sales at 1%/5% effective need the CA; see references/gst-rules.md")
        sac = str(item.get("sac", ""))
        if not re.fullmatch(r"\d{4}|\d{6}|\d{8}", sac):
            raise SpecError(f"item {n}: sac/hsn must be 4, 6 or 8 digits")
        qty, price = Decimal(str(item["qty"])), Decimal(str(item["rate"]))
        taxable = money(qty * price - Decimal(str(item.get("discount", 0))))
        if taxable <= 0:
            raise SpecError(f"item {n}: taxable value must be more than zero")
        half = money(taxable * rate / 200) if intra else Decimal(0)
        igst = Decimal(0) if intra else money(taxable * rate / 100)
        items.append({**item, "sac": sac, "qty": qty, "rate": price, "gst_rate": rate,
                      "taxable": taxable, "cgst": half, "sgst": half, "igst": igst})
    if not items:
        raise SpecError("at least one item is required")

    sums = {k: sum(i[k] for i in items) for k in ("taxable", "cgst", "sgst", "igst")}
    exact = sum(sums.values())
    total = exact.quantize(Decimal(1), ROUND_HALF_UP)
    received = money(Decimal(str(spec.get("amount_received", 0))))
    if not 0 <= received <= total:
        raise SpecError("amount_received must be between zero and the bill total")
    return {"kind": kind, "received": received, "number": number, "date": issued, "client": {**client, "gstin": gstin},
            "place": place, "intra": intra, "items": items, **sums, "round_off": total - exact, "total": total}


def read_register(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def update_register(path, bill, spec, profile, replace):
    """Return the new register rows, refusing a number already used this financial year."""
    def same(row):
        return (row["doc_type"] == bill["kind"] and row["number"] == bill["number"]
                and financial_year(date.fromisoformat(row["date"])) == financial_year(bill["date"]))

    rows = read_register(path)
    if any(r["seller_gstin"] != profile["gstin"] for r in rows):
        raise SpecError("this register belongs to another GSTIN; keep one register for each GSTIN")
    if any(same(r) for r in rows):
        if not replace:
            raise SpecError(f"{bill['number']} is already in the register for this financial year. "
                            "Use the next number, or --replace to correct it before the return is filed")
        rows = [r for r in rows if not same(r)]
    against = spec.get("against", {})
    for i in bill["items"]:
        rows.append({
            "seller_gstin": profile["gstin"], "doc_type": bill["kind"], "number": bill["number"], "date": bill["date"].isoformat(),
            "client": bill["client"]["name"], "client_gstin": bill["client"]["gstin"],
            "place_of_supply": bill["place"], "sac": i["sac"], "description": i["description"],
            "qty": i["qty"], "unit": i.get("unit", ""), "gst_rate": i["gst_rate"],
            "taxable": i["taxable"], "cgst": i["cgst"], "sgst": i["sgst"], "igst": i["igst"],
            "doc_total": bill["total"], "against_number": against.get("number", ""),
            "against_date": against.get("date", ""),
        })
    return rows


def write_register(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, REGISTER_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)


def render(bill, spec, profile, out, base, mark=""):
    page = Page(profile, base)
    day = lambda value: f"{date.fromisoformat(value):%d-%m-%Y}"
    num = lambda d: format(d.normalize(), "f")
    client, project, kind = bill["client"], spec.get("project", {}), bill["kind"]

    page.letterhead(f"{bill['date']:%d-%m-%Y}")
    page.title(TITLES[kind], f"No. {bill['number']}")

    bill_to = [f"**{client['name']}**", client["address"]]
    if client["gstin"]:
        bill_to.append(f"GSTIN: {client['gstin']}")
    elif kind != "quotation":
        bill_to.append("GSTIN: Unregistered")
    details = []
    for label, value in (("Project", project.get("name")), ("Site", project.get("address")),
                         ("Place of supply", f"{STATES[bill['place']]} ({bill['place']})"),
                         ("Valid until", spec.get("valid_until") and day(spec["valid_until"])),
                         ("Payment due", spec.get("due_date") and day(spec["due_date"])),
                         ("Tax payable under reverse charge", "No" if kind != "quotation" else ""),
                         ("IRN", spec.get("irn"))):
        if value:
            details.append(f"{label}: {value}")
    if kind == "credit_note":
        details.append(f"Against invoice: {spec['against']['number']} dated {day(spec['against']['date'])}")
    page.columns("Bill to", bill_to, "Details", details)

    rows = []
    for n, i in enumerate(bill["items"], 1):
        text = i["description"]
        if i.get("discount"):
            text += f"\nLess discount ₹{indian(Decimal(str(i['discount'])))}"
        rows.append([n, text, i["sac"], f"{num(i['qty'])} {i.get('unit', '')}", indian(i["rate"]),
                     f"{num(i['gst_rate'])}%", indian(i["taxable"])])
    page.table(["#", "Description", "SAC/HSN", "Qty", "Rate (₹)", "GST", "Taxable (₹)"], rows,
               [4, 38, 11, 12, 15, 8, 17], right={3, 4, 5, 6})

    lines = [("Taxable value", bill["taxable"])]
    second = "UTGST" if bill["place"] in UTGST_CODES else "SGST"
    for rate in sorted({i["gst_rate"] for i in bill["items"]}):
        group = [i for i in bill["items"] if i["gst_rate"] == rate]
        if bill["intra"]:
            lines += [(f"CGST @ {num(rate / 2)}%", sum(i["cgst"] for i in group)),
                      (f"{second} @ {num(rate / 2)}%", sum(i["sgst"] for i in group))]
        else:
            lines.append((f"IGST @ {num(rate)}%", sum(i["igst"] for i in group)))
    if bill["round_off"]:
        lines.append(("Round off", bill["round_off"]))
    page.totals(lines, "Total", bill["total"])
    if bill["received"]:
        page.totals([("Received", bill["received"])], "Balance due", bill["total"] - bill["received"])
    page.paragraph(f"**In words:** {rupees_in_words(bill['total'])}")

    for heading, key in (("Scope", "scope"), ("Terms", "terms")):
        if spec.get(key):
            page.heading(heading)
            page.items(spec[key], numbered=True)
    bank = profile.get("bank", {})
    if kind != "credit_note" and bank:
        page.heading("Bank details")
        page.paragraph(f"{bank.get('account_name', '')}, {bank.get('bank_name', '')}\n"
                       f"Account {bank.get('account_number', '')} · IFSC {bank.get('ifsc', '')}")
    page.signatures([profile["legal_name"]], stamp_first=True)
    page.save(out, f"{TITLES[kind]} {bill['number']}", mark)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--profile", type=Path, required=True)
    ap.add_argument("--register", type=Path)
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--sample", action="store_true")
    args = ap.parse_args(argv)
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        profile = json.loads(args.profile.read_text(encoding="utf-8"))
        bill = calculate(spec, profile)
        if not args.sample:
            if not gstin_ok(profile.get("gstin")):
                raise SpecError("the company GSTIN in the profile is missing or invalid; use --sample for a trial")
            if profile["gstin"][:2] != str(profile["state_code"]):
                raise SpecError("company state_code does not match the first two digits of its GSTIN")
            if "FILL-ME" in json.dumps(profile):
                raise SpecError("the company profile still has FILL-ME values")
        rows = None
        if bill["kind"] != "quotation":
            if args.register:
                rows = update_register(args.register, bill, spec, profile, args.replace)
            elif not args.sample:
                raise SpecError("--register is required so this document reaches the GST return")
        needs_irn = (profile.get("e_invoice_required") and bill["kind"] != "quotation"
                     and bill["client"]["gstin"] and not spec.get("irn"))
        stamp = "SAMPLE" if args.sample else "DRAFT - NO IRN" if needs_irn else ""
        render(bill, spec, profile, args.out, args.profile.resolve().parent, stamp)
        if rows is not None and not needs_irn:
            write_register(args.register, rows)
    except (SpecError, ValueError) as err:
        sys.exit(f"ERROR: {err}")
    except KeyError as err:
        sys.exit(f"ERROR: missing field {err}")
    print(f"{TITLES[bill['kind']]} {bill['number']} -> {args.out}")
    print(f"Place of supply: {STATES[bill['place']]} ({'CGST+SGST' if bill['intra'] else 'IGST'})")
    for key in ("taxable", "cgst", "sgst", "igst", "round_off", "total"):
        print(f"  {key:<10}{indian(bill[key]):>18}")
    if untaxed := [i["description"] for i in bill["items"] if i["gst_rate"] == 0]:
        print(f"CHECK WITH CA: no GST charged on {'; '.join(untaxed)}")
    if needs_irn:
        print("NOT RECORDED: get the IRN from the e-invoice portal, add it as 'irn', then run again.")


if __name__ == "__main__":
    main()
