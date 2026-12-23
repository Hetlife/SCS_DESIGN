import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "gate"), str(ROOT / "tools"), str(ROOT / ".claude/skills/design-language/scripts")]

import check  # noqa: E402
import gate  # noqa: E402
import house  # noqa: E402
import session_log  # noqa: E402

NAME = "2027-01-05_LAKE-HOUSE_REPAIR-COST_R0.docx"
TEXT = ["Repair cost for the lake house", "Wall repair ₹40,000.00", "Door repair ₹5,000.00", "Total ₹45,000.00"]


class Gate(unittest.TestCase):
    def setUp(self):
        self.outbox = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.outbox / gate.DRAFT).mkdir()

    def write(self, lines=TEXT, name=NAME):
        path = self.outbox / gate.DRAFT / name
        doc = Document()
        doc.core_properties.author, doc.core_properties.comments = "Example Company", ""
        for line in lines:
            doc.add_paragraph(line)
        doc.save(path)
        return path

    def sourced(self, path, answers=True):
        gate.start(path, "claude")
        record = gate.load(path)
        for row in record["amounts"]:
            row.update(kind="bill", source="Bill 12, 03-01-2027")
            if row["amount"] == "45,000.00":
                row.update(kind="calculated", source="Sum of the two bills", works={"adds": ["40,000", "5,000"]})
        for claim in record["claims"]:
            claim["source"] = "Signed test report"
        if answers:
            for answer in record["review"]["answers"].values():
                answer.update(result="pass", note="Read against bill 12")
        gate.save(path, record)
        return record

    def found(self, path):
        return "\n".join(gate.problems(path, gate.load(path)))

    def test_draft_to_approved(self):
        path = self.write()
        first = self.sourced(path)
        checked = gate.review(path, "chatgpt")
        with self.assertRaisesRegex(gate.GateError, "own message"):
            gate.approve(checked, "Owner", " ")
        done = gate.approve(checked, "Owner", "Yes, send the lake house repair cost")
        record = gate.load(done)
        self.assertEqual((done.parent.name, record["status"], record["id"]), (gate.APPROVED, gate.APPROVED, first["id"]))
        self.assertTrue(record["review"]["second_reader"])
        self.assertIn("Ready to send", gate.status(self.outbox)[0][2])

    def test_steps_cannot_be_skipped(self):
        path = self.write()
        with self.assertRaisesRegex(gate.GateError, "Run start"):
            gate.review(path, "chatgpt")
        self.sourced(path, answers=False)
        with self.assertRaisesRegex(gate.GateError, "not finished"):
            gate.review(path, "chatgpt")
        with self.assertRaisesRegex(gate.GateError, "2-checked"):
            gate.approve(path, "Owner", "yes")

    def test_unsourced_and_forced_amounts_are_stopped(self):
        path = self.write()
        gate.start(path, "claude")
        self.assertIn("No source yet for 3 amounts", self.found(path))
        gate.source(path, "bill", "Bill 12, 03-01-2027", ["40,000", "5000"])
        self.assertIn("No source yet for 1 amounts: 45,000.00", self.found(path))
        path = self.write([*TEXT[:3], "Total ₹60,000.00"])
        self.sourced(path)
        record = gate.load(path)
        record["amounts"][-1].update(kind="calculated", works={"adds": ["40,000", "5,000"]})
        gate.save(path, record)
        self.assertIn("does not add up", self.found(path))
        record["amounts"][-1]["works"] = {"adds": ["40,000", "5,000", "15,000"]}
        gate.save(path, record)
        self.assertIn("15,000, which is not an amount in this file", self.found(path))

    def test_estimates_and_statements_must_be_named(self):
        path = self.write(["Wall repair ₹40,000.00"])
        record = self.sourced(path)
        for kind, message in (("estimate", "does not say so"), ("statement", "someone's word")):
            record["amounts"][0]["kind"] = kind
            gate.save(path, record)
            self.assertIn(message, self.found(path))

    def test_claims_gst_wording_and_leftovers_are_stopped(self):
        path = self.write(["The slab was inspected — a seamless job", "GST 18% extra", "Contact [Name] by 31-02-2027",
                           "Company 27AAPFU" + "0939F1ZX"])
        gate.start(path, "claude")
        found = self.found(path)
        for text in ("inspected", "—", "seamless", "gst_basis", "[Name]", "not a real date", "GSTIN"):
            self.assertIn(text, found)

    def test_change_after_the_check_is_noticed(self):
        path = self.write()
        self.sourced(path)
        checked = gate.review(path, "claude")
        self.assertIn("same AI", gate.status(self.outbox)[0][2])
        with checked.open("ab") as f:
            f.write(b"x")
        self.assertIn("CHANGED", gate.status(self.outbox)[0][2])
        with self.assertRaisesRegex(gate.GateError, "changed"):
            gate.approve(checked, "Owner", "yes")

    def test_two_makers_cannot_take_one_file_and_sources_are_kept(self):
        path = self.write()
        self.sourced(path)
        with self.assertRaisesRegex(gate.GateError, "claude is working"):
            gate.start(path, "chatgpt")
        self.write([*TEXT, "Paid by cheque"])
        self.assertEqual(gate.start(path, "claude")["amounts"][0]["source"], "Bill 12, 03-01-2027")

    def test_new_revision_replaces_the_old_one(self):
        for name in (NAME, NAME.replace("_R0", "_R1")):
            path = self.write(name=name)
            self.sourced(path)
            gate.approve(gate.review(path, "chatgpt"), "Owner", "Yes")
        self.assertEqual([p.name[-7:] for p in gate.files(self.outbox / gate.APPROVED)], ["R1.docx"])
        self.assertEqual([p.name[-7:] for p in gate.files(self.outbox / gate.REPLACED)], ["R0.docx"])

    def test_amounts_are_told_apart_from_other_numbers(self):
        text = "₹5 lakh, Rs. 1,250 and 14,760.00 on 10-12-2026 for 2.40 m, SAC 998322, WO/26-27/001, 4.540, 18.00%"
        self.assertEqual({int(a) for a in gate.amounts(text)}, {500000, 1250, 14760})

    def test_typed_excel_numbers_need_a_source_and_formulas_do_not(self):
        book = house.workbook()
        sheet = book.active
        for cell, value in (("A1", 7000), ("A2", "=A1*2")):
            sheet[cell] = value
            sheet[cell].number_format = house.XLSX_MONEY
        path = self.outbox / gate.DRAFT / "2027-01-05_LAKE-HOUSE_BOQ_R0.xlsx"
        book.save(path)
        self.assertEqual([a["amount"] for a in gate.start(path, "claude")["amounts"]], ["7,000.00"])


class SharedSystem(unittest.TestCase):
    def test_private_data_is_found_and_never_printed(self):
        secrets = {"GSTIN": "24" + "ABCDE1234F" + "1Z5", "Aadhaar number": "4321 " + "8765 " + "2109",
                   "phone number": "+91 " + "98765 " + "43210", "access key": "ghp_" + "a" * 36,
                   "email address": "someone" + "@" + "firm.in"}
        for what, secret in secrets.items():
            found = check.scan("notes/x.md", f"first line\nvalue {secret}")
            self.assertIn(f"notes/x.md:2: {what}", found)
            self.assertNotIn(secret, " ".join(found))
        self.assertTrue(check.scan("a.md", "Visit to Rose Villa", ["rose villa"]))

    def test_a_commit_id_is_not_an_aadhaar_number(self):
        digits = "4321" + "8765" + "2109"
        commit = "ab" + digits + "c" * 26
        self.assertEqual(check.scan("a.md", f"baseline {commit}"), [])
        self.assertTrue(check.scan("a.md", f"baseline {commit} {digits}"))
        self.assertTrue(check.scan("a.md", f"ab{digits}c"))

    def test_repo_is_clean(self):
        done = subprocess.run([sys.executable, str(ROOT / "tools/check.py")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_session_log_is_short_and_harmless(self):
        event = {"ref": "refs/heads/chatgpt/boq", "commits": [{
            "id": "a" * 40, "timestamp": "2027-01-05T10:20:30+05:30", "message": "Add rates [x](http://a) @someone\n\nbody"}]}
        text = session_log.entry(event, ["a.py"])
        self.assertTrue(text.startswith("## 2027-01-05 10:20 chatgpt/boq\n- aaaaaaa Add rates"))
        self.assertIn("Files (1): a.py", text)
        for unwanted in ("@", "[", "body"):
            self.assertNotIn(unwanted, text)
        self.assertEqual(session_log.entry({"ref": "refs/heads/x", "commits": []}, []), "")

    def test_files_every_ai_loads_stay_small(self):
        for path in [ROOT / "AGENTS.md", *(ROOT / "notes").glob("*.md")]:
            with self.subTest(path.name):
                self.assertLessEqual(len(path.read_text(encoding="utf-8").splitlines()), 50 if path.name == "AGENTS.md" else 40)
        for path in (ROOT / ".claude/skills").glob("*/SKILL.md"):
            with self.subTest(path.parent.name):
                self.assertLessEqual(len(path.read_text(encoding="utf-8").splitlines()), 110)
        json.loads((ROOT / ".claude/settings.json").read_text())


if __name__ == "__main__":
    unittest.main()
