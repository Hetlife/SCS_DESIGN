#!/usr/bin/env python3
"""Build a company document as a PDF from a template and a JSON spec.

Usage:
  python build_document.py --list                 all templates
  python build_document.py --fields work-order    what a template needs
  python build_document.py SPEC.json OUT.pdf --profile company/profile.json [--final] [--sample]

--final    Remove the DRAFT mark from a document that a lawyer or the owner had to review.
--sample   Allow placeholder company details; stamps SAMPLE on the PDF.

Template rules: "{field}" inserts a value, "@field" inserts a whole list, and any line or section
that uses an optional field which was not given is left out.
"""
import argparse
import json
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "design-language" / "scripts"))
from house import Page, indian, money, rupees_in_words  # noqa: E402

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
COMMON = {"number": "document number", "date": "document date (YYYY-MM-DD)",
          "party": "other party: name and address"}
SUPPLIED = {"company", "party_name", "party_address", "project_name", "project_address", "number", "date"}
PLACEHOLDER = re.compile(r"\{(\w+)\}")


class SpecError(Exception):
    pass


class Missing(Exception):
    """A line uses an optional field that was not given."""


def load_template(name):
    path = TEMPLATES / f"{name}.json"
    if not re.fullmatch(r"[a-z-]+", name or "") or not path.exists():
        raise SpecError(f"no template called {name!r}; use --list to see them")
    return json.loads(path.read_text(encoding="utf-8"))


def number(value, label):
    try:
        return Decimal(str(value))
    except InvalidOperation:
        raise SpecError(f"{label} must be a number, not {value!r}") from None


def pretty(value):
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return f"{date.fromisoformat(value):%d-%m-%Y}"
    return str(value)


class Builder:
    def __init__(self, template, spec, profile, page):
        self.template, self.page = template, page
        needed = [k for k in (*COMMON, *template["required"]) if spec.get(k) in (None, "", [], {})]
        if needed:
            every = {**COMMON, **template["required"]}
            raise SpecError("missing: " + "; ".join(f"{k} ({every[k]})" for k in needed))
        known = {*COMMON, *template["required"], *template.get("optional", {}), "template", "project", "subject"}
        unknown = set(spec) - known
        if unknown:
            raise SpecError(f"this template has no field called {', '.join(sorted(unknown))}")
        if not spec["party"].get("name") or not spec["party"].get("address"):
            raise SpecError("party needs a name and an address")
        self.spec = spec
        project = spec.get("project", {})
        self.values = {k: v for k, v in spec.items() if isinstance(v, (str, int, float))}
        self.values.update(company=profile["legal_name"], party_name=spec["party"]["name"],
                           party_address=spec["party"]["address"], project_name=project.get("name"),
                           project_address=project.get("address"))
        for key in template.get("money", []):
            if spec.get(key) is not None:
                amount = number(spec[key], key)
                self.values[key] = f"₹{indian(amount)}"
                self.values[f"{key}_words"] = rupees_in_words(amount)

    def fill(self, text):
        def swap(match):
            value = self.values.get(match[1])
            if value in (None, ""):
                raise Missing
            return pretty(value)
        return PLACEHOLDER.sub(swap, text)

    def lines(self, source):
        """A list of lines: '@field' takes the person's own list, otherwise template text."""
        if isinstance(source, str) and source.startswith("@"):
            given = self.spec.get(source[1:]) or []
            return [pretty(v) for v in ([given] if isinstance(given, str) else given)]
        result = []
        for line in [source] if isinstance(source, str) else source:
            try:
                result.append(self.fill(line))
            except Missing:
                continue
        return result

    def build(self, blocks):
        for block in blocks:
            if "section" in block:
                if any(self.has_content(b) for b in block["blocks"]):
                    self.page.heading(block["section"])
                    self.build(block["blocks"])
            elif "table" in block:
                if self.has_content(block):
                    self.table(block)
            elif "sign" in block:
                self.page.signatures([self.fill(n) for n in block["sign"]], stamp_first=block["sign"][0] == "{company}")
            else:
                (kind, source), = block.items()
                lines = self.lines(source)
                if kind == "text":
                    for line in lines:
                        self.page.paragraph(line)
                elif kind in ("bullets", "numbered") and lines:
                    self.page.items(lines, numbered=kind == "numbered")

    def has_content(self, block):
        if "table" in block:
            return bool(self.spec.get(block["table"]))
        if "sign" in block or "section" in block:
            return True
        return bool(self.lines(next(iter(block.values()))))

    def table(self, block):
        columns, name = block["columns"], block["table"]
        rows, sums = [], {}
        for n, given in enumerate(self.spec[name], 1):
            given = dict(given)
            unknown = set(given) - {c["key"] for c in columns}
            if unknown:
                raise SpecError(f"{name} row {n}: unknown {', '.join(sorted(unknown))}")
            row = []
            for column in columns:
                key, kind = column["key"], column.get("type", "text")
                where = f"{name} row {n}: {key}"
                if "product" in column:
                    if key in given:
                        raise SpecError(f"{where} is worked out for you; remove it")
                    a, b = column["product"]
                    given[key] = money(number(given.get(a), f"{name} row {n}: {a}") * number(given.get(b), f"{name} row {n}: {b}"))
                elif "percent_of" in column:
                    base = number(self.spec.get(column["percent_of"]), column["percent_of"])
                    given[key] = money(base * number(given.get("percent"), f"{name} row {n}: percent") / 100)
                value = given.get(key, "")
                if value == "" and not column.get("optional"):
                    raise SpecError(f"{where} is missing")
                if kind in ("money", "percent") and value != "":
                    value = number(value, where)
                    sums[key] = sums.get(key, Decimal(0)) + value
                    value = indian(value) if kind == "money" else f"{format(value.normalize(), 'f')}%"
                row.append(pretty(value))
            rows.append(row)
        if block.get("percent_total") and sums.get("percent") != 100:
            raise SpecError(f"{name}: percentages add up to {sums.get('percent')}, not 100")
        right = {n for n, c in enumerate(columns) if c.get("type") in ("money", "percent", "number")}
        self.page.table([c["label"] for c in columns], rows, [c["width"] for c in columns], right)
        total = block.get("total")
        if not total:
            self.page.space(3)
            return
        amount = sums[total]
        rate = self.spec.get("gst_rate")
        if rate is None:
            self.page.totals([], "Total, GST not included", amount)
        else:
            gst = money(amount * number(rate, "gst_rate") / 100)
            amount += gst
            self.page.totals([("Value", amount - gst), (f"GST @ {rate}%", gst)], "Total including GST", amount)
        if block.get("words"):
            self.page.paragraph(f"**In words:** {rupees_in_words(amount)}")


def render(spec, profile, base, out, mark=""):
    template = load_template(spec.get("template"))
    page = Page(profile, base)
    builder = Builder(template, spec, profile, page)
    page.letterhead(pretty(spec["date"]))
    page.title(template["title"], f"No. {spec['number']}")
    project = spec.get("project", {})
    details = [f"{k}: {v}" for k, v in (("Project", project.get("name")), ("Site", project.get("address")),
                                        ("Subject", spec.get("subject"))) if v]
    page.columns(template["party"], [f"**{spec['party']['name']}**", spec["party"]["address"]],
                 "Details", details or [f"Date: {pretty(spec['date'])}"])
    builder.build(template["blocks"])
    page.save(out, f"{template['title']} {spec['number']}", mark)
    return template


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path, nargs="?")
    ap.add_argument("out", type=Path, nargs="?")
    ap.add_argument("--profile", type=Path)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--fields", metavar="TEMPLATE")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--sample", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.list:
            for path in sorted(TEMPLATES.glob("*.json")):
                print(f"{path.stem:<22}{json.loads(path.read_text(encoding='utf-8'))['use']}")
            return
        if args.fields:
            template = load_template(args.fields)
            for label, fields in (("REQUIRED", {**COMMON, **template["required"]}),
                                  ("OPTIONAL", {"project": "name and address", "subject": "one line",
                                                **template.get("optional", {})})):
                print(label)
                for key, meaning in fields.items():
                    print(f"  {key:<20}{meaning}")
            for block in tables(template["blocks"]):
                print(f"ROWS IN {block['table']}: " + ", ".join(
                    c["key"] + (" (optional)" if c.get("optional") else "")
                    for c in block["columns"] if not {"product", "percent_of"} & set(c)))
            return
        if not (args.spec and args.out and args.profile):
            ap.error("give SPEC.json, OUT.pdf and --profile")
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        profile = json.loads(args.profile.read_text(encoding="utf-8"))
        if not args.sample and "FILL-ME" in json.dumps(profile):
            raise SpecError("the company profile still has FILL-ME values; use --sample for a trial")
        review = load_template(spec.get("template")).get("review")
        mark = "SAMPLE" if args.sample else "DRAFT" if review and not args.final else ""
        template = render(spec, profile, args.profile.resolve().parent, args.out, mark)
    except (SpecError, ValueError) as err:
        sys.exit(f"ERROR: {err}")
    print(f"{template['title']} {spec['number']} -> {args.out}")
    if review:
        print(f"REVIEW NEEDED: {review}" + ("" if args.final else " Marked DRAFT until built with --final."))


def tables(blocks):
    for block in blocks:
        if "table" in block:
            yield block
        yield from tables(block.get("blocks", []))


if __name__ == "__main__":
    main()
