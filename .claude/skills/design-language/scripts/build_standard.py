#!/usr/bin/env python3
"""Print the company standard as a PDF, from SKILL.md and tokens.json.

    python build_standard.py out.pdf --profile company/profile.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import house  # noqa: E402


def blocks(markdown):
    """Yield (kind, value) for the headings, tables, lists and paragraphs in SKILL.md."""
    body = markdown.split("---", 2)[2].replace("`", "")
    for part in re.split(r"\n\s*\n", body):
        part = part.strip()
        if part.startswith("## "):
            yield "heading", part[3:]
        elif part.startswith("|"):
            rows = [[c.strip() for c in line.strip("|").split("|")] for line in part.splitlines()]
            yield "table", [rows[0], *rows[2:]]
        elif part.startswith("- "):
            yield "items", [" ".join(i.split()) for i in re.split(r"\n?^- ", part, flags=re.M) if i]
        elif part and not part.startswith("# "):
            yield "paragraph", " ".join(part.split())


def values_table(page):
    from reportlab.lib import colors
    tokens = house.TOKENS
    names = (("ink", "Text"), ("accent", "Accent"), ("grey", "Small print"), ("rule", "Thin lines"),
             ("input", "Cells to fill in Excel"))
    width = page.width / len(names)
    page.flow.append(page.grid(
        [[""] * len(names), [page.text(f"**{label}**\n{tokens[key]}") for key, label in names]], [width] * len(names),
        [("BACKGROUND", (n, 0), (n, 0), colors.HexColor(tokens[key])) for n, (key, _) in enumerate(names)]
        + [("INNERGRID", (0, 0), (-1, 0), 6, colors.white)], rowHeights=[14 * page.mm, None]))
    page.space(4)
    slide = tokens["slide"]
    page.table(["Measure", "A4 document", "Slide"], [
        ["Page size", "210 x 297 mm", f"{slide['width_mm']:.0f} x {slide['height_mm']:.0f} mm (16:9)"],
        ["Side margin", f"{tokens['margin_mm']} mm", f"{slide['margin_mm']} mm"],
        ["Title", f"{house.TITLE_SIZE} pt bold", f"{slide['title_size']} pt bold"],
        ["Body text", f"{tokens['body_size']} pt", f"{slide['body_size']} pt"],
        ["Captions and small print", f"{tokens['body_size'] - 1.5} pt", f"{slide['caption_size']} pt"],
    ], [40, 30, 30])
    page.space(4)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--profile", type=Path, required=True)
    args = ap.parse_args(argv)
    tokens = house.TOKENS
    page = house.Page(json.loads(args.profile.read_text(encoding="utf-8")), args.profile.resolve().parent)
    page.letterhead(house.pretty(tokens["updated"]))
    page.title("Company standard", f"A4 documents and slides, version {tokens['version']}")
    parts = list(blocks((house.SKILL / "SKILL.md").read_text(encoding="utf-8")))
    page.paragraph(parts[0][1])
    page.heading("Colours and sizes")
    values_table(page)
    for kind, value in parts[1:]:
        if kind == "table":
            page.table(value[0], value[1:], [22, 78])
            page.space(3)
        else:
            getattr(page, kind)(value)
    page.save(args.out, f"Company standard {tokens['version']}")
    print(f"Company standard {tokens['version']} -> {args.out}")


if __name__ == "__main__":
    main()
