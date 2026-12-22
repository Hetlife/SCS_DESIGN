#!/usr/bin/env python3
"""Build a BOQ workbook with live formulas from a JSON spec.

Usage: python build_boq.py SPEC.json OUT.xlsx

Sheets: Summary, BOQ, Measurements, RA Bill. See examples/boq.json for the format.
"""
import json
import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "design-language" / "scripts"))
from house import XLSX_FONT, XLSX_MONEY, xlsx_color  # noqa: E402

BOLD = Font(name=XLSX_FONT, bold=True)
BOLD_ACCENT = Font(name=XLSX_FONT, bold=True, color=xlsx_color("accent"))
INPUT = PatternFill("solid", fgColor=xlsx_color("input"))
LINE = Border(bottom=Side(style="thin", color=xlsx_color("rule")))
HEAD_LINE = Border(bottom=Side(style="medium", color=xlsx_color("ink")))
TOTAL_LINE = Border(top=Side(style="medium", color=xlsx_color("accent")))
MONEY = XLSX_MONEY
QTY = "#,##0.000"


def fail(message):
    sys.exit(f"ERROR: {message}")


def header(ws, row, titles, widths):
    for n, (title, width) in enumerate(zip(titles, widths), 1):
        cell = ws.cell(row, n, title)
        cell.font, cell.border = BOLD, HEAD_LINE
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[cell.column_letter].width = width
    ws.freeze_panes = ws.cell(row + 1, 1)
    ws.print_title_rows = f"{row}:{row}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def fill(ws, row, values, formats=None, font=None, border=LINE):
    for n, value in enumerate(values, 1):
        cell = ws.cell(row, n, value)
        cell.border = border
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if formats and formats.get(n):
            cell.number_format = formats[n]
        if font:
            cell.font = font


def validate(spec):
    codes = set()
    if not spec.get("sections"):
        fail("add at least one section")
    for section in spec["sections"]:
        for item in section["items"]:
            code = item.get("code")
            if not code or code in codes:
                fail(f"item code missing or repeated: {code!r}")
            codes.add(code)
            for key in ("description", "unit"):
                if not item.get(key):
                    fail(f"item {code}: {key} is missing")
            if bool(item.get("measurements")) == ("qty" in item):
                fail(f"item {code}: give either measurements or qty")
            for m in item.get("measurements", []):
                if not any(m.get(k) is not None for k in ("nos", "l", "b", "h")):
                    fail(f"item {code}: a measurement line has no numbers")
                if any((m.get(k) or 0) < 0 for k in ("nos", "l", "b", "h")):
                    fail(f"item {code}: use \"deduct\": true for deductions, not negative numbers")


def build(spec):
    validate(spec)
    book = Workbook()
    summary, boq = book.active, book.create_sheet("BOQ")
    summary.title = "Summary"
    meas, ra = book.create_sheet("Measurements"), book.create_sheet("RA Bill")

    header(meas, 1, ["Item", "Location / description", "Nos", "Length", "Breadth", "Height / depth", "Quantity"],
           [10, 46, 9, 11, 11, 14, 14])
    header(boq, 1, ["Item", "Description", "Unit", "Quantity", "Rate (₹)", "Amount (₹)", "Rate source"],
           [10, 62, 9, 13, 13, 17, 28])
    header(ra, 1, ["Item", "Description", "Unit", "BOQ quantity", "Rate (₹)", "Previous quantity",
                   "This bill quantity", "Total to date", "This bill (₹)", "To date (₹)", "Check"],
           [10, 46, 8, 12, 12, 12, 12, 12, 16, 16, 18])

    m = b = r = 2
    abstract, blanks = [], []
    for index, section in enumerate(spec["sections"], 1):
        label = f"{index}. {section['name']}"
        fill(boq, b, [label] + [None] * 6, font=BOLD_ACCENT)
        fill(ra, r, [label] + [None] * 10, font=BOLD_ACCENT)
        b, r = b + 1, r + 1
        first = b
        for item in section["items"]:
            if item.get("measurements"):
                start = m
                for line in item["measurements"]:
                    deduct = line.get("deduct")
                    text = ("Deduct: " if deduct else "") + line.get("where", "")
                    nos = line.get("nos", 1) * (-1 if deduct else 1)
                    fill(meas, m, [item["code"], text, nos, line.get("l"), line.get("b"), line.get("h"),
                                   f"=ROUND(PRODUCT(C{m}:F{m}),3)"], {4: QTY, 5: QTY, 6: QTY, 7: QTY})
                    m += 1
                qty = f"=SUM(Measurements!G{start}:G{m - 1})"
            else:
                qty = item["qty"]
            fill(boq, b, [item["code"], item["description"], item["unit"], qty, item.get("rate"),
                          f"=ROUND(D{b}*E{b},2)", item.get("rate_source", "")], {4: QTY, 5: MONEY, 6: MONEY})
            boq.cell(b, 5).fill = INPUT
            if item.get("rate") is None:
                blanks.append(item["code"])
                boq.cell(b, 7).value = "RATE NEEDED"
            fill(ra, r, [item["code"], item["description"], item["unit"], f"=BOQ!D{b}", f"=BOQ!E{b}", 0, 0,
                         f"=F{r}+G{r}", f"=ROUND(G{r}*E{r},2)", f"=ROUND(H{r}*E{r},2)",
                         f'=IF(H{r}>D{r},"Above BOQ quantity","")'],
                 {4: QTY, 5: MONEY, 6: QTY, 7: QTY, 8: QTY, 9: MONEY, 10: MONEY})
            for col in (6, 7):
                ra.cell(r, col).fill = INPUT
            b, r = b + 1, r + 1
        fill(boq, b, [None, f"Total: {section['name']}", None, None, None, f"=SUM(F{first}:F{b - 1})", None],
             {6: MONEY}, font=BOLD)
        abstract.append((label, b))
        b += 2
        r += 1

    last = r - 1
    retention = spec.get("retention_percent", 5)
    gst = spec.get("gst_percent", 18)
    fill(ra, r, [None, "Value of work"] + [None] * 6 + [f"=SUM(I2:I{last})", f"=SUM(J2:J{last})", None],
         {9: MONEY, 10: MONEY}, font=BOLD)
    fill(ra, r + 1, [None, "GST %", None, None, gst] + [None] * 3 +
         [f"=ROUND(I{r}*E{r + 1}/100,2)", f"=ROUND(J{r}*E{r + 1}/100,2)", None], {9: MONEY, 10: MONEY})
    fill(ra, r + 2, [None, "Less retention % (on value of work)", None, None, retention] + [None] * 3 +
         [f"=-ROUND(I{r}*E{r + 2}/100,2)", f"=-ROUND(J{r}*E{r + 2}/100,2)", None], {9: MONEY, 10: MONEY})
    fill(ra, r + 3, [None, "Less advance recovery and other deductions (enter as minus)"] + [None] * 6 + [0, 0, None],
         {9: MONEY, 10: MONEY})
    fill(ra, r + 4, [None, "Payable before TDS"] + [None] * 6 + [f"=SUM(I{r}:I{r + 3})", f"=SUM(J{r}:J{r + 3})", None],
         {9: MONEY, 10: MONEY}, font=BOLD)
    for row, cols in ((r + 1, (5,)), (r + 2, (5,)), (r + 3, (9, 10))):
        for col in cols:
            ra.cell(row, col).fill = INPUT

    summary.column_dimensions["A"].width, summary.column_dimensions["B"].width = 52, 20
    summary["A1"], summary["A1"].font = spec["project"], Font(name=XLSX_FONT, bold=True, size=14)
    summary["A2"] = f"Client: {spec.get('client', '')}"
    day = f"{date.fromisoformat(spec['date']):%d-%m-%Y}" if spec.get("date") else ""
    summary["A3"] = f"Location: {spec.get('location', '')}    Date: {day}    Revision: {spec.get('revision', 'R0')}"
    row = 5
    fill(summary, row, ["Section", "Amount (₹)"], font=BOLD, border=HEAD_LINE)
    for label, source in abstract:
        row += 1
        fill(summary, row, [label, f"=BOQ!F{source}"], {2: MONEY})
    work = row + 1
    fill(summary, work, ["Work total", f"=SUM(B6:B{row})"], {2: MONEY}, font=BOLD)
    contingency = spec.get("contingency_percent", 0)
    fill(summary, work + 1, [f"Contingency {contingency}%", f"=ROUND(B{work}*{contingency}/100,2)"], {2: MONEY})
    fill(summary, work + 2, [f"GST {gst}%", f"=ROUND((B{work}+B{work + 1})*{gst}/100,2)"], {2: MONEY})
    fill(summary, work + 3, ["Grand total", f"=SUM(B{work}:B{work + 2})"], {2: MONEY}, font=BOLD, border=TOTAL_LINE)
    row = work + 5
    if blanks:
        summary.cell(row, 1, f"INCOMPLETE: rates needed for {', '.join(blanks)}").font = BOLD_ACCENT
        row += 1
    notes = [f"Assumption: {n}" for n in spec.get("assumptions", [])] + [f"Not included: {n}" for n in spec.get("exclusions", [])]
    for note in notes + ["Shaded cells are for you to fill in or change."]:
        cell = summary.cell(row, 1, note)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        row += 1
    return book, blanks


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        book, blanks = build(spec)
    except KeyError as err:
        fail(f"missing field {err}")
    out = Path(sys.argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    book.save(out)
    print(f"Wrote {out}")
    if blanks:
        print(f"RATES NEEDED: {', '.join(blanks)}")


if __name__ == "__main__":
    main()
