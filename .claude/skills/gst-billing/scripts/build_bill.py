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
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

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
CENT = Decimal("0.01")
INK = colors.HexColor("#1f2a37")
RULE = colors.HexColor("#c9ced6")
BAND = colors.HexColor("#eef1f5")


class SpecError(Exception):
    pass


def money(value):
    return Decimal(value).quantize(CENT, ROUND_HALF_UP)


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


def indian(value):
    """1234567.5 -> 12,34,567.50"""
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(money(value)):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
        whole = f"{head},{tail}"
    return f"{sign}{whole}.{frac}"


def words(n):
    ones = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen "
            "Fifteen Sixteen Seventeen Eighteen Nineteen").split()
    tens = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()
    if n < 20:
        return ones[n]
    if n < 100:
        return tens[n // 10] + (f" {ones[n % 10]}" if n % 10 else "")
    for size, name in ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand"), (100, "Hundred")):
        if n >= size:
            rest = n % size
            return f"{words(n // size)} {name}" + (f" {words(rest)}" if rest else "")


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
    return {"kind": kind, "number": number, "date": issued, "client": {**client, "gstin": gstin},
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


def render(bill, spec, profile, out, base, stamp_text=""):
    assets = Path(__file__).resolve().parent.parent / "assets"
    pdfmetrics.registerFont(TTFont("Body", str(assets / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("Bold", str(assets / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Bold", italic="Body", boldItalic="Bold")
    normal = ParagraphStyle("n", fontName="Body", fontSize=8, leading=11, textColor=INK)
    right = ParagraphStyle("r", parent=normal, alignment=TA_RIGHT)
    head = ParagraphStyle("h", parent=normal, fontName="Bold", fontSize=13, leading=17)
    title = ParagraphStyle("t", parent=normal, fontName="Bold", fontSize=12, leading=16, alignment=TA_CENTER)
    P = lambda text, style=normal: Paragraph(text, style)
    e = lambda value: escape(str(value or ""))
    num = lambda d: format(d.normalize(), "f")
    width = A4[0] - 30 * mm

    def picture(key, w, h):
        if not profile.get(key):
            return ""
        path = base / profile[key]
        if not path.exists():
            raise SpecError(f"{key} not found: {path}")
        return Image(str(path), width=w, height=h, kind="proportional")

    seller = [P(e(profile["legal_name"]), head), P(e(profile["address"])),
              P(f"<b>GSTIN:</b> {e(profile['gstin'])} &nbsp; <b>PAN:</b> {e(profile.get('pan'))}"),
              P(f"{e(profile.get('email'))} &nbsp; {e(profile.get('phone'))}")]
    flow = [Table([[seller, picture("logo_path", 38 * mm, 20 * mm)]], colWidths=[width - 40 * mm, 40 * mm],
                  style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                         ("LEFTPADDING", (0, 0), (-1, -1), 0)]),
            Spacer(1, 3 * mm), P(TITLES[bill["kind"]], title), Spacer(1, 3 * mm)]

    client, project = bill["client"], spec.get("project", {})
    bill_to = [P("<b>Bill to</b>"), P(f"<b>{e(client['name'])}</b>"), P(e(client["address"]))]
    if client["gstin"]:
        bill_to.append(P(f"<b>GSTIN:</b> {client['gstin']}"))
    elif bill["kind"] != "quotation":
        bill_to.append(P("GSTIN: Unregistered"))
    details = [P(f"<b>No:</b> {e(bill['number'])}"), P(f"<b>Date:</b> {bill['date']:%d-%m-%Y}")]
    if spec.get("valid_until"):
        details.append(P(f"<b>Valid until:</b> {date.fromisoformat(spec['valid_until']):%d-%m-%Y}"))
    if spec.get("due_date"):
        details.append(P(f"<b>Payment due:</b> {date.fromisoformat(spec['due_date']):%d-%m-%Y}"))
    if bill["kind"] == "credit_note":
        original = spec["against"]
        details.append(P(f"<b>Against invoice:</b> {e(original['number'])} dated "
                         f"{date.fromisoformat(original['date']):%d-%m-%Y}"))
    if project.get("name"):
        details.append(P(f"<b>Project:</b> {e(project['name'])}"))
    if project.get("address"):
        details.append(P(f"<b>Site:</b> {e(project['address'])}"))
    details.append(P(f"<b>Place of supply:</b> {STATES[bill['place']]} ({bill['place']})"))
    if bill["kind"] != "quotation":
        details.append(P("<b>Tax payable under reverse charge:</b> No"))
    if spec.get("irn"):
        details.append(P(f"<b>IRN:</b> {e(spec['irn'])}"))
    flow += [Table([[bill_to, details]], colWidths=[width / 2] * 2,
                   style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.5, RULE),
                          ("LINEBEFORE", (1, 0), (1, 0), 0.5, RULE), ("TOPPADDING", (0, 0), (-1, -1), 5),
                          ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]), Spacer(1, 4 * mm)]

    rows = [[P("<b>#</b>"), P("<b>Description</b>"), P("<b>SAC/HSN</b>"), P("<b>Qty</b>", right),
             P("<b>Rate (₹)</b>", right), P("<b>GST</b>", right), P("<b>Taxable (₹)</b>", right)]]
    for n, i in enumerate(bill["items"], 1):
        text = e(i["description"])
        if i.get("discount"):
            text += f"<br/>Less discount ₹{indian(Decimal(str(i['discount'])))}"
        rows.append([P(str(n)), P(text), P(i["sac"]), P(f"{num(i['qty'])} {e(i.get('unit'))}", right),
                     P(indian(i["rate"]), right), P(f"{num(i['gst_rate'])}%", right), P(indian(i["taxable"]), right)])
    fixed = [8 * mm, 18 * mm, 22 * mm, 26 * mm, 13 * mm, 28 * mm]
    flow.append(Table(rows, colWidths=[fixed[0], width - sum(fixed), *fixed[1:]], repeatRows=1,
                      style=[("BACKGROUND", (0, 0), (-1, 0), BAND), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE), ("LEFTPADDING", (0, 0), (-1, -1), 4),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))

    totals = [("Taxable value", bill["taxable"])]
    second = "UTGST" if bill["place"] in UTGST_CODES else "SGST"
    for rate in sorted({i["gst_rate"] for i in bill["items"]}):
        group = [i for i in bill["items"] if i["gst_rate"] == rate]
        if bill["intra"]:
            totals += [(f"CGST @ {num(rate / 2)}%", sum(i["cgst"] for i in group)),
                       (f"{second} @ {num(rate / 2)}%", sum(i["sgst"] for i in group))]
        else:
            totals.append((f"IGST @ {num(rate)}%", sum(i["igst"] for i in group)))
    if bill["round_off"]:
        totals.append(("Round off", bill["round_off"]))
    cells = [["", P(k), P(indian(v), right)] for k, v in totals]
    cells.append(["", P("<b>Total</b>"), P(f"<b>₹{indian(bill['total'])}</b>", right)])
    flow += [Table(cells, colWidths=[width - 82 * mm, 46 * mm, 36 * mm],
                   style=[("BACKGROUND", (1, -1), (-1, -1), BAND), ("LINEABOVE", (1, -1), (-1, -1), 0.8, INK),
                          ("TOPPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]),
             Spacer(1, 2 * mm), P(f"<b>In words:</b> Rupees {words(int(bill['total']))} Only"), Spacer(1, 4 * mm)]

    for heading, key in (("Scope", "scope"), ("Terms", "terms")):
        if spec.get(key):
            flow += [P(f"<b>{heading}</b>")] + [P(f"{n}. {e(t)}") for n, t in enumerate(spec[key], 1)] + [Spacer(1, 3 * mm)]

    bank = profile.get("bank", {})
    bank_block = "" if bill["kind"] == "credit_note" else [
        P("<b>Bank details</b>"), P(e(bank.get("account_name"))), P(e(bank.get("bank_name"))),
        P(f"A/c: {e(bank.get('account_number'))}"), P(f"IFSC: {e(bank.get('ifsc'))}")]
    signature = [P(f"For <b>{e(profile['legal_name'])}</b>", right),
                 picture("stamp_path", 30 * mm, 18 * mm) or Spacer(1, 16 * mm), P("Authorised signatory", right)]
    flow.append(KeepTogether(Table([[bank_block, signature]], colWidths=[width / 2] * 2,
                                   style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                                          ("LINEABOVE", (0, 0), (-1, 0), 0.5, RULE)])))

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 7)
        canvas.setFillColor(colors.grey)
        canvas.drawCentredString(A4[0] / 2, 8 * mm, f"{bill['number']}  |  Page {doc.page}")
        if stamp_text:
            canvas.setFont("Bold", 48)
            canvas.setFillColor(colors.Color(0.8, 0.1, 0.1, alpha=0.16))
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(40)
            canvas.drawCentredString(0, 0, stamp_text)
        canvas.restoreState()

    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=13 * mm,
                      bottomMargin=15 * mm, title=f"{TITLES[bill['kind']]} {bill['number']}",
                      author=profile["legal_name"]).build(flow, onFirstPage=page, onLaterPages=page)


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
        args.out.parent.mkdir(parents=True, exist_ok=True)
        render(bill, spec, profile, args.out, args.profile.resolve().parent, stamp)
        if rows is not None and not needs_irn:
            write_register(args.register, rows)
    except SpecError as err:
        sys.exit(f"ERROR: {err}")
    except KeyError as err:
        sys.exit(f"ERROR: missing field {err}")
    print(f"{TITLES[bill['kind']]} {bill['number']} -> {args.out}")
    print(f"Place of supply: {STATES[bill['place']]} ({'CGST+SGST' if bill['intra'] else 'IGST'})")
    for key in ("taxable", "cgst", "sgst", "igst", "round_off", "total"):
        print(f"  {key:<10}{indian(bill[key]):>18}")
    if needs_irn:
        print("NOT RECORDED: get the IRN from the e-invoice portal, add it as 'irn', then run again.")


if __name__ == "__main__":
    main()
