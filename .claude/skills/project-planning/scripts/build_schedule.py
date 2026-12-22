#!/usr/bin/env python3
"""Build a project schedule with critical path, order dates and a Gantt chart.

Usage: python build_schedule.py SPEC.json OUT.xlsx [--as-of YYYY-MM-DD]

Durations are working days. See examples/schedule.json for the format.
"""
import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "design-language" / "scripts"))
from house import XLSX_FONT, xlsx_color  # noqa: E402

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
HEAD_LINE = Border(bottom=Side(style="medium", color=xlsx_color("ink")))
BAR = PatternFill("solid", fgColor=xlsx_color("grey"))
CRITICAL = PatternFill("solid", fgColor=xlsx_color("accent"))


def fail(message):
    sys.exit(f"ERROR: {message}")


def ordered(tasks):
    """Tasks sorted so that each comes after the ones it depends on."""
    done, result, waiting = set(), [], list(tasks.values())
    while waiting:
        ready = [t for t in waiting if set(t.get("after", [])) <= done]
        if not ready:
            fail(f"these tasks depend on each other in a loop: {', '.join(t['id'] for t in waiting)}")
        for t in ready:
            result.append(t)
            done.add(t["id"])
        waiting = [t for t in waiting if t["id"] not in done]
    return result


def plan(spec):
    tasks = {}
    for t in spec["tasks"]:
        if t["id"] in tasks:
            fail(f"task id {t['id']} is repeated")
        if not isinstance(t["days"], int) or t["days"] < 1:
            fail(f"task {t['id']}: days must be a whole number of at least 1")
        if not 0 <= t.get("percent", 0) <= 100:
            fail(f"task {t['id']}: percent must be 0 to 100")
        tasks[t["id"]] = dict(t)
    for t in tasks.values():
        for other in t.get("after", []):
            if other not in tasks:
                fail(f"task {t['id']} depends on unknown task {other}")

    off = set(spec.get("weekly_off", ["sun"]))
    if not off <= set(DAYS) or len(off) == 7:
        fail(f"weekly_off must use {', '.join(DAYS)} and leave at least one working day")
    holidays = {date.fromisoformat(h) for h in spec.get("holidays", [])}
    calendar = []
    day = date.fromisoformat(spec["start"])
    # Work in day numbers first, then look up real dates.
    order = ordered(tasks)
    for t in order:
        t["es"] = max((tasks[a]["ef"] for a in t.get("after", [])), default=0)
        t["ef"] = t["es"] + t["days"]
    length = max(t["ef"] for t in order)
    while len(calendar) < length:
        if DAYS[day.weekday()] not in off and day not in holidays:
            calendar.append(day)
        day += timedelta(days=1)
    for t in reversed(order):
        followers = [f for f in tasks.values() if t["id"] in f.get("after", [])]
        t["lf"] = min((f["lf"] - f["days"] for f in followers), default=length)
        t["float"] = t["lf"] - t["ef"]
        t["start"], t["finish"] = calendar[t["es"]], calendar[t["ef"] - 1]
        lead = t.get("order_lead_days")
        t["order_by"] = t["start"] - timedelta(days=lead) if lead else None
    return list(tasks.values()), calendar


def status(task, as_of, calendar):
    done = task.get("percent", 0)
    passed = sum(1 for d in calendar[task["es"]:task["ef"]] if d <= as_of)
    expected = round(100 * passed / task["days"])
    if done == 100:
        return expected, "Done"
    if done < expected:
        return expected, "Behind"
    return expected, "On track" if done or expected else "Not started"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = ap.parse_args()
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        tasks, calendar = plan(spec)
    except KeyError as err:
        fail(f"missing field {err}")

    book = Workbook()
    ws = book.active
    ws.title = "Schedule"
    ws["A1"], ws["A1"].font = spec["project"], Font(name=XLSX_FONT, bold=True, size=14)
    ws["A2"] = (f"Start {calendar[0]:%d-%m-%Y}, finish {calendar[-1]:%d-%m-%Y}, {len(calendar)} working days. "
                f"Status on {args.as_of:%d-%m-%Y}. Orange = critical: a delay here delays handover.")
    titles = ["ID", "Task", "Responsible", "After", "Days", "Start", "Finish", "Spare days", "Order by",
              "% done", "% expected", "Status"]
    widths = [6, 38, 18, 10, 7, 12, 12, 8, 12, 8, 10, 12]
    weeks = []
    monday = calendar[0] - timedelta(days=calendar[0].weekday())
    while monday <= calendar[-1]:
        weeks.append(monday)
        monday += timedelta(days=7)
    for n, title in enumerate(titles + weeks, 1):
        cell = ws.cell(4, n, title)
        cell.font, cell.border = Font(name=XLSX_FONT, bold=True), HEAD_LINE
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        if n > len(titles):
            cell.number_format = "dd mmm"
        ws.column_dimensions[get_column_letter(n)].width = widths[n - 1] if n <= len(titles) else 7

    behind, orders = [], []
    for row, t in enumerate(tasks, 5):
        expected, state = status(t, args.as_of, calendar)
        if state == "Behind":
            behind.append(t["name"])
        if t["order_by"] and not t.get("ordered") and t["order_by"] <= args.as_of + timedelta(days=14):
            orders.append(f"{t['name']} (by {t['order_by']:%d-%m-%Y})")
        values = [t["id"], t["name"], t.get("who", ""), ", ".join(t.get("after", [])), t["days"], t["start"],
                  t["finish"], t["float"], t["order_by"], t.get("percent", 0), expected, state]
        for n, value in enumerate(values, 1):
            cell = ws.cell(row, n, value)
            if isinstance(value, date):
                cell.number_format = "dd-mm-yyyy"
        for n, week in enumerate(weeks, len(titles) + 1):
            if t["start"] <= week + timedelta(days=6) and t["finish"] >= week:
                ws.cell(row, n).fill = CRITICAL if t["float"] == 0 else BAR
    ws.freeze_panes = "C5"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    args.out.parent.mkdir(parents=True, exist_ok=True)
    book.save(args.out)
    print(f"Finish {calendar[-1]:%d-%m-%Y}, {len(calendar)} working days -> {args.out}")
    print("Critical: " + ", ".join(t["name"] for t in tasks if t["float"] == 0))
    print("Behind: " + (", ".join(behind) or "none"))
    print("Order now or within 14 days: " + (", ".join(orders) or "none"))


if __name__ == "__main__":
    main()
