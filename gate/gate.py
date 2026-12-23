#!/usr/bin/env python3
"""The approval gate for every file that leaves the company. Any person or AI can run it.

    python gate/gate.py start   outbox/1-draft/FILE --maker claude     open a record and list what needs a source
    python gate/gate.py source  outbox/1-draft/FILE --kind bill --from "Bill 12, 03-01-2027" 40,000 5,000
                                                                       give the source of these amounts
    python gate/gate.py check   outbox/1-draft/FILE                    look for mistakes a computer can find
    python gate/gate.py review  outbox/1-draft/FILE --by chatgpt       close the AI check, move to 2-checked
    python gate/gate.py approve outbox/2-checked/FILE --by NAME --words "the owner's own message"
    python gate/gate.py status  outbox                                 what is waiting, and for whom

Rules: gate/README.md. The record is FILE.gate.json, next to the file.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
for skill in ("design-language", "gst-billing"):
    sys.path.insert(0, str(HERE.parent / ".claude" / "skills" / skill / "scripts"))
from build_bill import gstin_ok  # noqa: E402
from house import indian  # noqa: E402

QUESTIONS = json.loads((HERE / "checklist.json").read_text(encoding="utf-8"))
STYLE = json.loads((HERE / "style.json").read_text(encoding="utf-8"))
DRAFT, CHECKED, APPROVED, REPLACED = STAGES = ("1-draft", "2-checked", "3-approved", "4-replaced")
KINDS = {
    "bill": "a bill, receipt or payment record",
    "quote": "a written quotation or rate list",
    "boq": "a BOQ",
    "agreed": "a price or term fixed by the owner or a signed paper",
    "measured": "a site measurement or drawing",
    "calculated": "worked out from other amounts in this record; fill works",
    "estimate": "our estimate; the file must call it an estimate or approximate",
    "statement": "someone told us; the file must say who stated it",
}
MARKS = r"\b(SAMPLE|DRAFT|FILL-ME|TBD|TBC|LOREM IPSUM|RATE NEEDED|ADD PICTURE)\b|\[(?:INSERT|NAME|DATE|AMOUNT|CLIENT)[^\]]*\]|\{\w+\}"
TOOLS = r"chatgpt|openai|claude|anthropic|gemini|copilot|python-docx|python-pptx|openpyxl|anonymous|unspecified"
AMOUNT = re.compile(
    r"(?P<sign>₹|\bRs\.?|\bINR)\s*(?P<a>\d[\d,]*(?:\.\d+)?)(?:\s*(?P<unit>lakhs?|crores?)\b)?"
    r"|(?<![\w.,/-])(?P<b>\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+\.\d{2})(?![\d/-]|\.\d|\s*(?:%|mm\b|cm\b|m\b|m2\b|sq|cum\b|kg\b|ft\b|x\s))",
    re.I)


class GateError(Exception):
    pass


# Reading files --------------------------------------------------------------
def read(path):
    """Text, page count and author details of a file. Numbers typed into Excel cells are included; formulas are not."""
    kind = path.suffix.lower()
    if kind == ".pdf":
        from pypdf import PdfReader
        pdf = PdfReader(path)
        pages = [p.extract_text() or "" for p in pdf.pages]
        if not all(p.strip() for p in pages):
            raise GateError("some pages have no readable text. Export the file again instead of scanning it")
        return "\n".join(pages), len(pages), " ".join(str(v) for v in (pdf.metadata or {}).values())
    if kind == ".docx":
        from docx import Document
        doc = Document(path)
        parts = [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells]
        for section in doc.sections:
            parts += [p.text for p in (*section.header.paragraphs, *section.footer.paragraphs)]
        return "\n".join(parts), None, properties(doc.core_properties)
    if kind == ".pptx":
        from pptx import Presentation
        deck = Presentation(path)
        parts = [t for page in (*deck.slide_layouts, *deck.slides) for t in shape_text(page.shapes)]
        for slide in deck.slides:
            if slide.has_notes_slide:
                parts.append(slide.notes_slide.notes_text_frame.text)
        return "\n".join(parts), len(deck.slides), properties(deck.core_properties)
    if kind == ".xlsx":
        from openpyxl import load_workbook
        book = load_workbook(path)
        parts = []
        for cell in (c for ws in book for row in ws.iter_rows() for c in row if c.value is not None):
            money = "0.00" in cell.number_format and "0.000" not in cell.number_format
            if isinstance(cell.value, (int, float)) and money:
                parts.append(f"{cell.parent.title} {cell.coordinate}: ₹{Decimal(str(cell.value)):.2f}")
            elif isinstance(cell.value, str) and not cell.value.startswith("="):
                parts.append(cell.value)
        return "\n".join(parts), len(book.worksheets), properties(book.properties)
    raise GateError(f"cannot read {kind or 'this'} files. Use PDF, DOCX, PPTX or XLSX")


def properties(props):
    names = ("author", "creator", "last_modified_by", "lastModifiedBy", "comments", "description", "title")
    return " ".join(str(getattr(props, n, "") or "") for n in names)


def shape_text(shapes):
    for shape in shapes:
        if shape.shape_type == 6:
            yield from shape_text(shape.shapes)
        elif getattr(shape, "has_table", False) and shape.has_table:
            yield from (c.text for r in shape.table.rows for c in r.cells)
        elif shape.has_text_frame and not (shape.is_placeholder and shape.text_frame.text.startswith("Click to")):
            yield shape.text_frame.text


def value(text):
    try:
        return Decimal(str(text).replace(",", "").replace("₹", "").strip())
    except InvalidOperation:
        raise GateError(f"not an amount: {text}") from None


def around(text, start, end, room=50):
    return " ".join(text[max(0, start - room):end + room].split())


def amounts(text):
    """Every amount of money in the text, once, with the words around it."""
    found = {}
    for m in AMOUNT.finditer(text):
        number = value(m["a"] or m["b"])
        unit = (m["unit"] or "").lower()
        number *= 100000 if unit.startswith("lakh") else 10000000 if unit else 1
        if number:
            found.setdefault(number, around(text, *m.span()))
    return found


def claims(text):
    found = {}
    for word in STYLE["needs_proof"]:
        m = re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.I)
        if m:
            found[word] = around(text, *m.span())
    return found


# Records --------------------------------------------------------------------
def record_path(path):
    return path.with_name(path.name + ".gate.json")


def load(path):
    if not path.exists():
        raise GateError(f"file not found: {path}")
    record = record_path(path)
    if not record.exists():
        raise GateError(f"{path.name} has no record. Run start first")
    return json.loads(record.read_text(encoding="utf-8"))


def save(path, record):
    record_path(path).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def move(path, stage):
    target = path.parent.parent / stage / path.name
    if target.exists():
        raise GateError(f"{path.name} is already in {stage}. Raise the revision number")
    target.parent.mkdir(exist_ok=True)
    save(path, {**load(path), "status": stage})
    shutil.move(path, target)
    shutil.move(record_path(path), record_path(target))
    return target


def in_stage(path, stage):
    if path.parent.name != stage:
        raise GateError(f"the file must be in the {stage} folder, not {path.parent.name}")


# Steps ----------------------------------------------------------------------
def start(path, maker):
    in_stage(path, DRAFT)
    text, _, _ = read(path)
    old = {}
    for stage in STAGES[1:]:
        if (path.parent.parent / stage / path.name).exists():
            raise GateError(f"{path.name} is already in {stage}. Raise the revision number")
    if record_path(path).exists():
        old = load(path)
        if old["maker"] != maker:
            raise GateError(f"{old['maker']} is working on this file. Choose another task, or agree on it with the owner")
    sourced = {value(a["amount"]): a for a in old.get("amounts", [])}
    proven = {c["word"]: c for c in old.get("claims", [])}
    record = {
        "format": 1, "id": old.get("id") or uuid.uuid4().hex, "status": DRAFT, "file": path.name, "maker": maker, "started": old.get("started", now()), "sha256": digest(path),
        "amounts": [{**{"kind": "", "source": ""}, **sourced.get(n, {}), "amount": indian(n), "where": where}
                    for n, where in amounts(text).items()],
        "claims": [{**{"source": ""}, **proven.get(w, {}), "word": w, "where": where} for w, where in claims(text).items()],
        "gst_basis": old.get("gst_basis", ""),
        "review": {"pages_read": 0, "answers": {q: {"ask": ask, "result": "", "note": ""} for q, ask in QUESTIONS.items()}},
        "approval": None,
    }
    save(path, record)
    return record


def source(path, kind, text, chosen):
    """Give one source to several amounts at once."""
    record = load(path)
    known = {value(a["amount"]): a for a in record["amounts"]}
    if unknown := [a for a in chosen if value(a) not in known]:
        raise GateError(f"not in this file: {', '.join(unknown)}")
    for a in chosen:
        known[value(a)].update(kind=kind, source=text)
    save(path, record)


def calculated(row, known):
    """Check the sum in works: {"adds": [...], "less": [...]}, {"times": [a, b]} or {"percent": [rate, base]}."""
    works = row.get("works") or {}
    if "times" in works:
        result = value(works["times"][0]) * value(works["times"][1])
        inputs = []
    elif "percent" in works:
        result = value(works["percent"][0]) * value(works["percent"][1]) / 100
        inputs = [works["percent"][1]]
    elif works.get("adds"):
        inputs = [*works["adds"], *works.get("less", [])]
        result = sum(map(value, works["adds"])) - sum(map(value, works.get("less", [])))
    else:
        return "has no works to show how it was calculated"
    unknown = [i for i in inputs if value(i) not in known]
    if unknown:
        return f"uses {', '.join(map(str, unknown))}, which is not an amount in this file"
    if abs(result - value(row["amount"])) > 1:
        return f"does not add up: the works give {indian(result)}"
    return ""


def problems(path, record):
    """Everything a computer can find wrong. An empty list means ready for the AI check."""
    text, _, details = read(path)
    flat = " ".join(text.split())
    low = flat.lower().replace("’", "'")
    out = []
    if digest(path) != record["sha256"]:
        return ["The file changed after the record was opened. Run start again; your sources are kept"]
    marks = sorted({m.group(0) for m in re.finditer(MARKS, flat)} | {
        m.group(0) for m in re.finditer(MARKS, flat, re.I) if not m.group(1) or m.group(0)[0] in "[{"})
    out += [f"Unfinished mark left in the file: {m}" for m in marks]
    for phrase, better in STYLE["never"].items():
        if phrase in low if not phrase.isalpha() else re.search(rf"\b{re.escape(phrase)}", low):
            out.append(f"Wording: \"{phrase}\". {better}")
    if re.search("[\U0001F300-\U0001FAFF\u2705\u2728\u274C]", flat):
        out.append("Emoji in the file")
    if tool := re.search(TOOLS, details, re.I):
        out.append(f"File details name a tool ({tool.group(0)}). Put the company as author")

    known = {value(a["amount"]): a for a in record["amounts"]}
    unsourced = []
    for number, where in amounts(text).items():
        row = known.get(number)
        if not row:
            out.append(f"{indian(number)} is not in the record: \"{where}\"")
            continue
        if not row["kind"] or len(row["source"].strip()) < 5:
            unsourced.append(row["amount"])
            continue
        name = f"{row['amount']} (\"{row['where'][:70]}\")"
        if row["kind"] not in KINDS:
            out.append(f"{name}: kind must be one of {', '.join(KINDS)}")
        elif row["kind"] == "calculated" and (fault := calculated(row, known)):
            out.append(f"{name}: {fault}")
        elif row["kind"] == "estimate" and not re.search(r"estimat|approx|market rate|indicative", low):
            out.append(f"{name}: it is an estimate, but the file does not say so")
        elif row["kind"] == "statement" and not re.search(r"\bstat(ed|ement)\b|\breport(ed|s) by\b|\baccording to\b|\binformed\b|\bsays?\b", low):
            out.append(f"{name}: it rests on someone's word, but the file does not say so")
    if unsourced:
        out.append(f"No source yet for {len(unsourced)} amounts: {'; '.join(unsourced)}")
    proven = {c["word"]: c for c in record["claims"]}
    for word, where in claims(text).items():
        if len(proven.get(word, {}).get("source", "").strip()) < 5:
            out.append(f"\"{word}\" needs its proof, or a note that it is not a claim: \"{where}\"")
    if re.search(r"\b[CSI]?GST\b", flat) and len(record["gst_basis"].strip()) < 10:
        out.append("gst_basis is empty. Say which rate applies and why, or why none is charged")
    for number in set(re.findall(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]{3}\b", flat)):
        if not gstin_ok(number):
            out.append(f"GSTIN {number} is not valid")
    for day, month, year in re.findall(r"\b(\d{2})-(\d{2})-(\d{4})\b", flat):
        try:
            datetime(int(year), int(month), int(day))
        except ValueError:
            out.append(f"{day}-{month}-{year} is not a real date")
    return out


def must_pass(path, record):
    if found := problems(path, record):
        raise GateError("not ready:\n- " + "\n- ".join(found))


def review(path, by):
    in_stage(path, DRAFT)
    record = load(path)
    must_pass(path, record)
    _, pages, _ = read(path)
    found = []
    if pages and record["review"].get("pages_read") != pages:
        found.append(f"pages_read must be {pages}, the number of pages, slides or sheets")
    for key, ask in QUESTIONS.items():
        answer = record["review"]["answers"].get(key, {})
        if answer.get("result") == "problem":
            found.append(f"{key}: {answer.get('note')}")
        elif answer.get("result") not in ("pass", "not_applicable") or len(answer.get("note", "").strip()) < 10:
            found.append(f"{key} needs a result (pass, problem or not_applicable) and a note on what you checked: {ask}")
    if found:
        raise GateError("the AI check is not finished:\n- " + "\n- ".join(found))
    record["review"].update(by=by, at=now(), second_reader=by != record["maker"])
    save(path, record)
    return move(path, CHECKED)


def series(name):
    """Name without its revision, and the revision number."""
    stem = Path(name).stem
    m = re.search(r"_R(\d+)$", stem)
    return (stem[:m.start()], int(m[1])) if m else (stem, 0)


def approve(path, by, words):
    in_stage(path, CHECKED)
    record = load(path)
    if not record["review"].get("by"):
        raise GateError("this file has not passed the AI check")
    if not words.strip():
        raise GateError("copy the owner's own message into --words")
    must_pass(path, record)
    record["approval"] = {"by": by, "words": words, "at": now()}
    save(path, record)
    done = move(path, APPROVED)
    name, revision = series(done.name)
    for other in files(done.parent):
        old_name, old_revision = series(other.name)
        if other.suffix == done.suffix and old_name == name and old_revision < revision:
            move(other, REPLACED)
    return done


def files(folder):
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith((".", "~"))
                  and not p.name.endswith(".gate.json"))


def status(outbox):
    """One line for each file: stage, name, and what happens next."""
    rows = []
    for stage in STAGES[:3]:
        for path in files(outbox / stage):
            if not record_path(path).exists():
                note = "NO RECORD. Do not send"
            else:
                record = load(path)
                reader = record["review"].get("by")
                if digest(path) != record["sha256"]:
                    note = "CHANGED after its record was made. Do not send; put it back in 1-draft"
                elif stage == DRAFT:
                    note = f"{record['maker']} is working on it"
                elif not reader or stage == APPROVED and not record["approval"]:
                    note = "SKIPPED a step. Do not send"
                elif stage == CHECKED:
                    note = f"waiting for the owner. Made by {record['maker']}, checked by {reader}"
                    note += "" if record["review"]["second_reader"] else " (same AI, so read it with more care)"
                else:
                    note = f"approved by {record['approval']['by']}. Ready to send"
            rows.append((stage, path.name, note))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("start", "source", "check", "review", "approve", "status"))
    ap.add_argument("path", type=Path)
    ap.add_argument("amounts", nargs="*", help="for source: the amounts that share it")
    ap.add_argument("--kind", choices=KINDS)
    ap.add_argument("--from", dest="origin", default="", help="the paper or person the amounts come from")
    ap.add_argument("--maker", help="who made the file, such as claude or chatgpt")
    ap.add_argument("--by", help="who checked or approved it")
    ap.add_argument("--words", default="", help="the owner's message that approves this file")
    args = ap.parse_args(argv)
    path = args.path.resolve()
    try:
        if args.step == "start":
            if not args.maker:
                ap.error("start needs --maker")
            record = start(path, args.maker.lower())
            print(f"Fill in {record_path(path).name}: {len(record['amounts'])} amounts, {len(record['claims'])} claims")
            print("Kinds of source: " + "; ".join(f"{k} = {v}" for k, v in KINDS.items()))
        elif args.step == "source":
            if not (args.kind and args.origin and args.amounts):
                ap.error("source needs --kind, --from and at least one amount")
            source(path, args.kind, args.origin, args.amounts)
        elif args.step == "check":
            must_pass(path, load(path))
            print("No mistakes found by the computer. Next: the AI check")
        elif args.step == "review":
            if not args.by:
                ap.error("review needs --by")
            print(f"Checked. Waiting for the owner: {review(path, args.by.lower())}")
        elif args.step == "approve":
            if not args.by:
                ap.error("approve needs --by")
            print(f"Approved and ready to send: {approve(path, args.by, args.words)}")
        else:
            for row in status(path) or [("", "Nothing here", "")]:
                print(" | ".join(filter(None, row)))
    except GateError as err:
        sys.exit(f"STOP: {err}")


if __name__ == "__main__":
    main()
