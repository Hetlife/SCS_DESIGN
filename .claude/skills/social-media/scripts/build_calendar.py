#!/usr/bin/env python3
"""Build the media team's workbook from a content plan, and list what blocks each post.

Usage: python build_calendar.py PLAN.json OUT.xlsx [--as-of YYYY-MM-DD]

Sheets: Plan, Calendar, Scripts, Shoots, Numbers. See examples/calendar.json for the format. Limits and due days are in
config.json. A post marked approved or posted while something still blocks it stops the build.
"""
import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parent / "design-language" / "scripts"))
from house import XLSX_FONT, workbook, xlsx_color  # noqa: E402

CONFIG = json.loads((SKILL / "config.json").read_text(encoding="utf-8"))
STYLE = json.loads((SKILL.parents[2] / "gate" / "style.json").read_text(encoding="utf-8"))
JOBS = ("script", "shoot", "edit", "post", "owner_yes")
INPUT = PatternFill("solid", fgColor=xlsx_color("input"))
LINE = Border(bottom=Side(style="thin", color=xlsx_color("rule")))
HEAD_LINE = Border(bottom=Side(style="medium", color=xlsx_color("ink")))


def fail(message):
    sys.exit(f"ERROR: {message}")


def text_of(value):
    """Every piece of text inside a post, joined."""
    if isinstance(value, dict):
        return "\n".join(map(text_of, value.values()))
    if isinstance(value, list):
        return "\n".join(map(text_of, value))
    return str(value)


def blockers(post):
    """What must be settled before this post can go out."""
    found, caption = [], post["caption"]
    low = caption.lower()
    tags = post.get("hashtags", [])
    if re.search(r"\[[^\]]+\]", text_of(post)):
        found.append("Fill the gaps in [brackets]")
    if post.get("project") and not post.get("permission"):
        found.append("Client's written permission")
    if post.get("people") and not post.get("people_consent"):
        found.append("Consent of the people shown")
    if post["image"] == "render" and "render" not in low:
        found.append("Caption must say render")
    if post["image"] == "ai" and not re.search(r"\bAI\b", caption):
        found.append("Caption must say AI")
    if post["image"] == "reference" and not (post.get("credit") and post["credit"].lower() in low):
        found.append("Name the source in the caption")
    if post.get("paid"):
        labels = [re.escape(x.lower()) for x in CONFIG["disclosure_labels"]]
        if not re.search(rf"(?:{'|'.join(labels)})(?!\w)", low):
            found.append("Paid or gifted: add an allowed label")
    if post.get("property") and not (post.get("rera") and post["rera"].lower() in low):
        found.append("RERA registration number in the caption")
    if post.get("boost") and not post.get("boost_cleared"):
        found.append("Paid promotion not cleared")
    if len(tags) + len(re.findall(r"#\w", caption)) > CONFIG["max_hashtags"]:
        found.append(f"More than {CONFIG['max_hashtags']} hashtags")
    if len("\n\n".join([caption, " ".join(tags)])) > CONFIG["max_caption"]:
        found.append(f"Caption over {CONFIG['max_caption']} characters")
    if not post.get("alt"):
        found.append("Alt text")
    everything = text_of(post).lower()
    found += [f"Wording \"{w}\": {why}" for w, why in STYLE["never"].items()
              if re.search(rf"(?<!\w){re.escape(w)}(?!\w)" if w[0].isalnum() else re.escape(w), everything)]
    return found


def plan(spec):
    """Posts and shoots with real dates, sorted, with due dates and blockers."""
    launch = date.fromisoformat(spec["launch"])
    missing = [j for j in JOBS if not spec["team"].get(j)]
    if missing:
        fail(f"team: say who does {', '.join(missing)}")
    shoots = {}
    for s in spec.get("shoots", []):
        if s["id"] in shoots:
            fail(f"shoot id {s['id']} is repeated")
        shoots[s["id"]] = {**s, "date": launch + timedelta(days=s["day"]), "posts": []}
    posts, ids, slots, before = [], set(), set(), CONFIG["days_before"]
    if not spec["posts"]:
        fail("add at least one post")
    for raw in spec["posts"]:
        p = {**raw, "date": launch + timedelta(days=raw["day"])}
        name = f"post {p['id']}"
        if p["id"] in ids:
            fail(f"{name} is repeated")
        ids.add(p["id"])
        for key, allowed in (("format", CONFIG["formats"]), ("kind", CONFIG["kinds"]),
                             ("status", CONFIG["statuses"]), ("image", ["photo", "render", "ai", "reference"])):
            if p[key] not in allowed:
                fail(f"{name}: {key} must be one of {', '.join(allowed)}")
        if not p["platforms"] or not set(p["platforms"]) <= set(CONFIG["platforms"]):
            fail(f"{name}: platforms must be from {', '.join(CONFIG['platforms'])}")
        for platform in p["platforms"]:
            if (platform, p["date"], p["time"]) in slots:
                fail(f"{name}: another post goes on {platform} at the same time")
            slots.add((platform, p["date"], p["time"]))
        p["edit_by"] = p["date"] - timedelta(days=before["edit"])
        p["yes_by"] = p["date"] - timedelta(days=before["owner_yes"])
        p["script_by"] = p["date"] - timedelta(days=before["script_no_shoot"])
        if p.get("shoot"):
            if p["shoot"] not in shoots:
                fail(f"{name}: unknown shoot {p['shoot']}")
            shoot = shoots[p["shoot"]]
            if shoot["date"] >= p["edit_by"]:
                fail(f"{name}: the shoot on {shoot['date']:%d-%m-%Y} leaves no time before the edit is due "
                     f"on {p['edit_by']:%d-%m-%Y}")
            shoot["posts"].append(p)
            p["script_by"] = shoot["date"] - timedelta(days=before["script_before_shoot"])
        p["blockers"] = blockers(p)
        if p["blockers"] and p["status"] in ("approved", "posted"):
            fail(f"{name} is marked {p['status']} but is blocked: {'; '.join(p['blockers'])}")
        posts.append(p)
    posts.sort(key=lambda p: (p["date"], p["time"]))
    return launch, posts, sorted(shoots.values(), key=lambda s: s["date"])


def next_due(post):
    """The next job on this post and its date, from its status."""
    return {"idea": ("script", post["script_by"]), "script": ("script", post["script_by"]),
            "shoot": ("edit", post["edit_by"]), "edit": ("edit", post["edit_by"]),
            "check": ("owner_yes", post["yes_by"]), "approved": ("post", post["date"])}.get(post["status"])


def write(cell, value, bold=False, color="ink"):
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"  # a caption that starts with = stays text
    cell.font = Font(name=XLSX_FONT, bold=bold, color=xlsx_color(color))
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    if isinstance(value, date):
        cell.number_format = "ddd dd-mm-yyyy"
        cell.alignment = Alignment(horizontal="left", vertical="top")


def sheet(book, name, title, columns, row=3):
    """A sheet with a title, a header row and print settings."""
    ws = book.create_sheet(name)
    ws["A1"].value, ws["A1"].font = title, Font(name=XLSX_FONT, bold=True, size=14)
    for n, (heading, width) in enumerate(columns, 1):
        cell = ws.cell(row, n)
        write(cell, heading, bold=True)
        cell.border = HEAD_LINE
        ws.column_dimensions[cell.column_letter].width = width
    ws.freeze_panes = f"C{row + 1}"  # ws.cell() here would add an empty row
    ws.print_title_rows = f"{row}:{row}"
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws


def add(ws, values, tinted=(), accent=()):
    row = ws.max_row + 1
    for n, value in enumerate(values, 1):
        cell = ws.cell(row, n)
        write(cell, value, color="accent" if n in accent else "ink")
        cell.border = LINE
        if n in tinted:
            cell.fill = INPUT
    return row


def lines(items, numbered=False):
    return "\n".join(f"{n}. {x}" if numbered else x for n, x in enumerate(items, 1))


def choose(ws, column, options, last):
    rule = DataValidation(type="list", formula1=f'"{",".join(options)}"', allow_blank=True)
    ws.add_data_validation(rule)
    rule.add(f"{column}4:{column}{last}")


def build(spec, launch, posts, shoots, as_of):
    book = workbook()
    book.remove(book.active)
    team = spec["team"]

    ws = sheet(book, "Plan", spec["title"], [("What", 34), ("Detail", 70), ("Who", 22), ("By", 18), ("Done", 10)])
    ws["A2"].value = f"Launch {launch:%d-%m-%Y}. {len(posts)} posts, {len(shoots)} shoots. Made on {as_of:%d-%m-%Y}."
    for item in spec.get("notes", []):
        add(ws, [item["what"], item["detail"]])
    for item in spec.get("setup", []):
        add(ws, [item["what"], item.get("detail", ""), item["who"], launch + timedelta(days=item["day"]),
                 item.get("done", "")], tinted=(5,))

    ws = sheet(book, "Calendar", "CALENDAR", [
        ("Post", 7), ("Subject", 34), ("Goes out", 17), ("Time", 8), ("Where", 14), ("Format", 10), ("Kind", 10),
        ("Shoot", 8), ("Script by", 17), ("Edit by", 17), ("Owner's yes by", 17), ("Status", 11),
        ("Blocked by", 40)])
    ws["A2"].value = "Change the status as work moves. A post goes out only when nothing blocks it and the owner has said yes."
    for p in posts:
        last = add(ws, [p["id"], p["subject"], p["date"], p["time"], ", ".join(p["platforms"]), p["format"], p["kind"],
                        p.get("shoot", ""), p["script_by"], p["edit_by"], p["yes_by"], p["status"],
                        lines(p["blockers"]) or "Nothing"], tinted=(12,), accent=(13,) if p["blockers"] else ())
    choose(ws, "L", CONFIG["statuses"], last)

    ws = sheet(book, "Scripts", "SCRIPTS AND CAPTIONS", [
        ("Post", 7), ("Subject", 24), ("Hook", 28), ("Shots or slides", 52), ("Words spoken", 48), ("Caption", 52),
        ("Hashtags", 20), ("Alt text", 28)])
    for p in posts:
        add(ws, [p["id"], p["subject"], p["hook"], lines(p["shots"], numbered=True), lines(p.get("words", [])),
                 p["caption"], lines(p.get("hashtags", [])), p.get("alt", "")])

    ws = sheet(book, "Shoots", "SHOOTS", [
        ("Shoot", 7), ("Place", 28), ("Date", 17), ("For post", 9), ("Shots", 62), ("Bring and arrange", 40),
        ("Done", 10)])
    for s in shoots:
        for n, p in enumerate(s["posts"] or [None]):
            add(ws, [s["id"], s["place"], s["date"], p["id"] if p else "", lines(p["shots"], numbered=True) if p else "",
                     lines(s.get("bring", [])) if n == 0 else "", ""], tinted=(7,))

    names = ["Reach", "Average watch, seconds", "Likes", "Comments", "Saves", "Sends", "Profile visits", "Enquiries"]
    ws = sheet(book, "Numbers", "NUMBERS", [("Post", 7), ("Subject", 34), ("Where", 14), ("Format", 10),
                                             ("Read on", 17)] + [(x, 12) for x in names] + [("Sends per thousand reached", 14)])
    ws["A2"].value = "Fill the shaded cells from the app on the date shown, seven days after the post. Leave unknown ones empty."
    for p in posts:
        for platform in p["platforms"]:
            row = add(ws, [p["id"], p["subject"], platform, p["format"], p["date"] + timedelta(days=7)] + [None] * 9,
                      tinted=range(6, 14))
            ws.cell(row, 14).value = f'=IF(OR(F{row}="",F{row}=0,K{row}=""),"",ROUND(K{row}/F{row}*1000,1))'
    return book, team


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = ap.parse_args()
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        launch, posts, shoots = plan(spec)
        book, team = build(spec, launch, posts, shoots, args.as_of)
    except KeyError as err:
        fail(f"missing field {err}")
    except ValueError as err:
        fail(err)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    book.save(args.out)
    print(f"{len(posts)} posts from {posts[0]['date']:%d-%m-%Y} to {posts[-1]['date']:%d-%m-%Y} -> {args.out}")
    late = [(p["id"], *next_due(p)) for p in posts if next_due(p) and next_due(p)[1] < args.as_of]
    print("Late: " + (", ".join(f"{i} ({team[job]}, due {due:%d-%m-%Y})" for i, job, due in late) or "none"))
    print("Blocked:" + ("".join(f"\n  {p['id']}: {'; '.join(p['blockers'])}" for p in posts if p["blockers"]) or " none"))
    if (args.as_of - date.fromisoformat(CONFIG["checked"])).days > 92:
        print("CHECK: the posting rules were last checked over three months ago")


if __name__ == "__main__":
    main()
