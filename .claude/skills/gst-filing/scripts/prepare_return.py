#!/usr/bin/env python3
"""Prepare GSTR-1 and GSTR-3B working papers from the sales and purchase registers.

Usage:
  python prepare_return.py --sales invoices.csv --purchases purchases.csv \
      --from 2026-12 [--to 2026-12] --home-state 24 --out return.xlsx \
      [--credit-igst 0 --credit-cgst 0 --credit-sgst 0]

A three-month range is treated as a QRMP (quarterly) return. Nothing is submitted.
"""
import argparse
import calendar
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Border, Font, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "design-language" / "scripts"))
from house import XLSX_FONT, XLSX_MONEY, xlsx_color  # noqa: E402

TAXES = ("igst", "cgst", "sgst")
CONFIG = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))
B2C_LARGE = Decimal(CONFIG["b2c_large_invoice_above"])
# States whose quarterly GSTR-3B is due on the 22nd; the rest are due on the 24th.
QRMP_22 = set(CONFIG["quarterly_gstr3b_due_22nd_states"])
PURCHASE_FIELDS = {"supplier", "supplier_gstin", "number", "date", "taxable", "igst", "cgst", "sgst",
                   "in_gstr2b", "itc_eligible", "reverse_charge"}


def read(path, required):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = required - set(reader.fieldnames or [])
        if missing:
            sys.exit(f"ERROR: {path} is missing columns: {', '.join(sorted(missing))}")
        rows = []
        for line, row in enumerate(reader, 2):
            try:
                row["date"] = date.fromisoformat(row["date"])
                for key in ("taxable", "doc_total", "qty", "gst_rate", *TAXES):
                    if key in row:
                        row[key] = Decimal(row[key] or 0)
            except (ValueError, InvalidOperation):
                sys.exit(f"ERROR: {path} line {line}: bad date or number (dates must be YYYY-MM-DD)")
            for key in ("in_gstr2b", "itc_eligible", "reverse_charge"):
                if key in row:
                    value = row[key].strip().lower()
                    if value not in ("yes", "no"):
                        sys.exit(f"ERROR: {path} line {line}: {key} must be yes or no")
                    row[key] = value == "yes"
            rows.append(row)
        return rows


def signed(row, key):
    return -row[key] if row["doc_type"] == "credit_note" else row[key]


def add(rows, key=lambda r, k: r[k]):
    return {k: sum((key(r, k) for r in rows), Decimal(0)) for k in ("taxable", *TAXES)}


def set_off(liability, credit):
    """Use credit in the legal order: IGST credit first, then CGST and SGST credit.

    CGST credit never pays SGST and SGST credit never pays CGST.
    """
    due = {k: max(v, Decimal(0)) for k, v in liability.items()}
    left = dict(credit)
    used = []

    def pay(source, target, limit=None):
        amount = min(left[source], due[target])
        if limit is not None:
            amount = min(amount, limit)
        if amount > 0:
            left[source] -= amount
            due[target] -= amount
            used.append((source, target, amount))

    pay("igst", "igst")
    # Put leftover IGST credit first where the head's own credit falls short.
    for head in ("cgst", "sgst"):
        pay("igst", head, max(due[head] - left[head], Decimal(0)))
    for head in ("cgst", "sgst"):
        pay("igst", head)
    for head in ("cgst", "sgst"):
        pay(head, head)
    for head in ("cgst", "sgst"):
        pay(head, "igst")
    return due, left, used


def group(rows, keys):
    out = defaultdict(list)
    for r in rows:
        out[tuple(r[k] for k in keys)].append(r)
    return out


def due_dates(end, quarterly, home):
    y, m = (end.year + 1, 1) if end.month == 12 else (end.year, end.month + 1)
    if quarterly:
        return date(y, m, 13), date(y, m, 22 if home in QRMP_22 else 24)
    return date(y, m, 11), date(y, m, 20)


def sheet(book, title, header, rows, notes=()):
    ws = book.create_sheet(title)
    for note in notes:
        ws.append([note])
    ws.append(header)
    for cell in ws[ws.max_row]:
        cell.font = Font(name=XLSX_FONT, bold=True)
        cell.border = Border(bottom=Side(style="medium", color=xlsx_color("ink")))
    ws.freeze_panes = f"A{ws.max_row + 1}"
    for row in rows:
        ws.append(row)
    for n, head in enumerate(header, 1):
        longest = max([len(str(head))] + [len(str(r[n - 1])) for r in rows if len(r) >= n])
        ws.column_dimensions[get_column_letter(n)].width = min(longest + 3, 48)
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, Decimal):
                cell.number_format = XLSX_MONEY
            elif isinstance(cell.value, date):
                cell.number_format = "dd-mm-yyyy"
    return ws


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sales", required=True)
    ap.add_argument("--purchases", required=True)
    ap.add_argument("--from", dest="start", required=True, help="YYYY-MM")
    ap.add_argument("--to", dest="end", help="YYYY-MM, last month of a quarter")
    ap.add_argument("--home-state", required=True, help="first two digits of our GSTIN")
    for tax in TAXES:
        ap.add_argument(f"--credit-{tax}", type=Decimal, default=Decimal(0), help="opening credit ledger balance")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    try:
        start = date.fromisoformat(args.start + "-01")
        last = date.fromisoformat((args.end or args.start) + "-01")
    except ValueError:
        sys.exit("ERROR: months must be written YYYY-MM")
    end = last.replace(day=calendar.monthrange(last.year, last.month)[1])
    months = (last.year - start.year) * 12 + last.month - start.month + 1
    if months not in (1, 3) or (months == 3 and start.month not in (1, 4, 7, 10)):
        sys.exit("ERROR: the period must be one month or a full quarter (starting Jan, Apr, Jul or Oct)")

    sales_all = read(args.sales, {"seller_gstin", "doc_type", "number", "date", "client", "client_gstin", "place_of_supply", "sac",
                                  "gst_rate", "taxable", "doc_total", "against_number", "against_date", *TAXES})
    purchases_all = read(args.purchases, PURCHASE_FIELDS)
    if len({r["seller_gstin"] for r in sales_all}) > 1:
        sys.exit("ERROR: the sales register mixes GSTINs; each GSTIN files its own return")
    sales = [r for r in sales_all if start <= r["date"] <= end]
    purchases = [r for r in purchases_all if start <= r["date"] <= end]
    issues = []

    invoices = [r for r in sales if r["doc_type"] == "tax_invoice"]
    notes = [r for r in sales if r["doc_type"] == "credit_note"]
    home = args.home_state.zfill(2)

    def is_large(place, total):
        return place != home and total > B2C_LARGE

    originals = {r["number"]: r["doc_total"] for r in sales_all if r["doc_type"] == "tax_invoice"}
    for r in notes:
        if r["against_number"] not in originals:
            issues.append(["Credit note", r["number"], f"Original invoice {r['against_number']} is not in the register"])

    b2b, b2cl, b2cs = [], [], []
    for r in invoices:
        if r["client_gstin"]:
            b2b.append(r)
        elif is_large(r["place_of_supply"], r["doc_total"]):
            b2cl.append(r)
        else:
            b2cs.append(r)
    cdnr, cdnur = [], []
    for r in notes:
        if r["client_gstin"]:
            cdnr.append(r)
        elif is_large(r["place_of_supply"], originals.get(r["against_number"], r["doc_total"])):
            cdnur.append(r)
        else:
            b2cs.append(r)  # small B2C credit notes are netted in table 7

    book = Workbook()
    book.remove(book.active)
    tax_head = ["Taxable", "IGST", "CGST", "SGST"]

    def lines(rows, first):
        result = []
        for (number, rate), rs in sorted(group(rows, ("number", "gst_rate")).items()):
            t = add(rs)
            result.append([*first(rs[0]), rate, t["taxable"], *(t[k] for k in TAXES)])
        return result

    invoice_head = ["GSTIN", "Client", "Invoice", "Date", "Invoice value", "Place of supply", "Rate %", *tax_head]
    invoice_row = lambda r: [r["client_gstin"], r["client"], r["number"], r["date"], r["doc_total"], r["place_of_supply"]]
    note_head = ["GSTIN", "Client", "Note", "Date", "Original invoice", "Original date", "Note value",
                 "Place of supply", "Rate %", *tax_head]
    note_row = lambda r: [r["client_gstin"], r["client"], r["number"], r["date"], r["against_number"],
                          r["against_date"], r["doc_total"], r["place_of_supply"]]

    out_net = add(sales, signed)
    rcm = [r for r in purchases if r["reverse_charge"]]
    normal = [r for r in purchases if not r["reverse_charge"]]
    claim = [r for r in normal if r["itc_eligible"] and r["in_gstr2b"]]
    rcm_claim = [r for r in rcm if r["itc_eligible"]]
    for r in normal:
        if r["itc_eligible"] and not r["in_gstr2b"]:
            issues.append(["Purchase", r["number"], f"{r['supplier']}: not in GSTR-2B, credit held back. Ask them to file"])
    numbers = defaultdict(set)
    for r in purchases_all:
        key = (r["supplier_gstin"] or r["supplier"], r["number"])
        if r["date"] in numbers[key]:
            issues.append(["Purchase", r["number"], f"{r['supplier']}: same bill entered twice"])
        numbers[key].add(r["date"])

    rcm_tax, itc, rcm_itc = add(rcm), add(claim), add(rcm_claim)
    liability = {k: out_net[k] for k in TAXES}
    for k, v in liability.items():
        if v < 0:
            issues.append(["Return", k.upper(), "Credit notes exceed sales; ask the CA how to report the negative"])
    credit = {k: itc[k] + rcm_itc[k] + getattr(args, f"credit_{k}") for k in TAXES}
    cash, left, used = set_off(liability, credit)
    gstr1_due, gstr3b_due = due_dates(end, months == 3, home)

    period = f"{start:%b %Y}" if months == 1 else f"{start:%b %Y} to {end:%b %Y}"
    sheet(book, "Summary", ["Item", "Taxable", "IGST", "CGST", "SGST", "Total tax"], [
        *[[label, t["taxable"], *(t[k] for k in TAXES), sum(t[k] for k in TAXES)] for label, t in (
            ("3.1(a) Sales less credit notes", out_net), ("3.1(d) Purchases under reverse charge", rcm_tax),
            ("4(A)(5) Input credit in GSTR-2B", itc), ("4(A)(3) Input credit on reverse charge", rcm_itc))],
        ["Opening credit", "", *(getattr(args, f"credit_{k}") for k in TAXES),
         sum(getattr(args, f"credit_{k}") for k in TAXES)],
        *[[f"Credit used: {s.upper()} to {t.upper()}", "", *(a if k == t else "" for k in TAXES), a] for s, t, a in used],
        ["Cash to pay on sales", "", *(cash[k] for k in TAXES), sum(cash.values())],
        ["Cash to pay on reverse charge", "", *(rcm_tax[k] for k in TAXES), sum(rcm_tax[k] for k in TAXES)],
        ["Total cash to pay", "", *(cash[k] + rcm_tax[k] for k in TAXES), sum(cash[k] + rcm_tax[k] for k in TAXES)],
        ["Credit carried forward", "", *(left[k] for k in TAXES), sum(left.values())],
    ], [f"GST return working paper: {period}",
        f"GSTR-1 due {gstr1_due:%d-%m-%Y}, GSTR-3B due {gstr3b_due:%d-%m-%Y} (check the portal for extensions)",
        "Working paper only. The CA or owner checks it against the portal and files it."])

    sheet(book, "GSTR1 B2B (4A)", invoice_head, lines(b2b, invoice_row))
    sheet(book, "GSTR1 B2C large (5)", invoice_head, lines(b2cl, invoice_row))
    b2cs_rows = []
    for (place, rate), rs in sorted(group(b2cs, ("place_of_supply", "gst_rate")).items()):
        t = add(rs, signed)
        b2cs_rows.append([place, rate, t["taxable"], *(t[k] for k in TAXES)])
    sheet(book, "GSTR1 B2C small (7)", ["Place of supply", "Rate %", *tax_head], b2cs_rows)
    sheet(book, "GSTR1 Credit notes (9B)", note_head, lines(cdnr, note_row) + lines(cdnur, note_row))
    hsn = []
    for label, rows in (("B2B", b2b + cdnr), ("B2C", b2cl + b2cs + cdnur)):
        for (sac, rate), rs in sorted(group(rows, ("sac", "gst_rate")).items()):
            t = add(rs, signed)
            hsn.append([label, sac, rate, t["taxable"], *(t[k] for k in TAXES)])
    sheet(book, "GSTR1 HSN (12)", ["Type", "SAC/HSN", "Rate %", *tax_head], hsn)
    docs = []
    for label, rows in (("Invoices", invoices), ("Credit notes", notes)):
        found = sorted({r["number"] for r in rows})
        if found:
            docs.append([label, found[0], found[-1], len(found)])
    sheet(book, "GSTR1 Documents (13)", ["Type", "First", "Last", "Count"], docs,
          ["Check for gaps in the numbers and add any cancelled documents by hand."])
    inter = [r for r in sales if not r["client_gstin"] and r["igst"]]
    table32 = []
    for (place,), rs in sorted(group(inter, ("place_of_supply",)).items()):
        t = add(rs, signed)
        table32.append([place, t["taxable"], t["igst"]])
    sheet(book, "GSTR3B 3.2", ["Place of supply", "Taxable", "IGST"], table32,
          ["Inter-state sales to unregistered clients"])
    sheet(book, "Purchases", ["Supplier", "GSTIN", "Bill", "Date", *tax_head, "In 2B", "Eligible", "Reverse charge", "Credit taken"],
          [[r["supplier"], r["supplier_gstin"], r["number"], r["date"], r["taxable"], *(r[k] for k in TAXES),
            *("yes" if r[k] else "no" for k in ("in_gstr2b", "itc_eligible", "reverse_charge")),
            "yes" if r in claim or r in rcm_claim else "no"] for r in purchases])
    sheet(book, "Check these", ["Where", "Document", "Issue"], issues or [["", "", "No issues found by the script"]])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    book.save(args.out)

    print(f"{period}: {len({r['number'] for r in invoices})} invoices, {len({r['number'] for r in notes})} credit notes, "
          f"{len(purchases)} purchase bills")
    print(f"Tax on sales {sum(liability.values()):,.2f} | cash to pay {sum(cash.values()) + sum(rcm_tax[k] for k in TAXES):,.2f}")
    print(f"GSTR-1 due {gstr1_due:%d-%m-%Y} | GSTR-3B due {gstr3b_due:%d-%m-%Y}")
    print(f"{len(issues)} item(s) to check -> {args.out}")


if __name__ == "__main__":
    main()
