import csv
import json
import re
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image
from pptx import Presentation

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude" / "skills"
for name in ("company-documents", "design-language", "gst-billing", "gst-filing", "presentations", "project-planning"):
    sys.path.insert(0, str(SKILLS / name / "scripts"))

import build_bill  # noqa: E402
import build_deck  # noqa: E402
import build_document  # noqa: E402
import build_schedule  # noqa: E402
import house  # noqa: E402
import prepare_return  # noqa: E402

D = Decimal
VALID_GSTIN = "27AAPFU0939F1ZV"  # widely published format example


def run(script, *args):
    return subprocess.run([sys.executable, str(SKILLS / script), *map(str, args)], capture_output=True, text=True)


class Billing(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((SKILLS / "gst-billing/examples/tax_invoice.json").read_text())
        self.profile = json.loads((ROOT / "company/profile.example.json").read_text())

    def test_same_state_splits_tax(self):
        bill = build_bill.calculate(self.spec, self.profile)
        self.assertEqual((bill["taxable"], bill["cgst"], bill["sgst"], bill["igst"], bill["total"]),
                         (D(164000), D(14760), D(14760), D(0), D(193520)))

    def test_property_state_decides_tax_not_client_state(self):
        self.spec["project"]["state_code"] = "27"
        bill = build_bill.calculate(self.spec, self.profile)
        self.assertEqual((bill["cgst"], bill["igst"]), (D(0), D(29520)))

    def test_property_state_is_required(self):
        del self.spec["project"]["state_code"]
        with self.assertRaises(build_bill.SpecError):
            build_bill.calculate(self.spec, self.profile)

    def test_amount_received_cannot_exceed_total(self):
        self.spec["amount_received"] = 100000
        self.assertEqual(build_bill.calculate(self.spec, self.profile)["received"], D(100000))
        self.spec["amount_received"] = 200000
        with self.assertRaises(build_bill.SpecError):
            build_bill.calculate(self.spec, self.profile)

    def test_gstin_check_digit(self):
        self.assertTrue(build_bill.gstin_ok(VALID_GSTIN))
        self.assertFalse(build_bill.gstin_ok(VALID_GSTIN[:-1] + "A"))

    def test_indian_format_and_words(self):
        self.assertEqual(house.indian(D("12345678.5")), "1,23,45,678.50")
        self.assertEqual(house.indian(D(999)), "999.00")
        self.assertEqual(house.words(1234567),
                         "Twelve Lakh Thirty Four Thousand Five Hundred Sixty Seven")

    def test_placeholder_profile_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run("gst-billing/scripts/build_bill.py", SKILLS / "gst-billing/examples/tax_invoice.json",
                         Path(tmp) / "a.pdf", "--profile", ROOT / "company/profile.example.json",
                         "--register", Path(tmp) / "r.csv")
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((Path(tmp) / "r.csv").exists())

    def test_each_gstin_keeps_its_own_register(self):
        bill = build_bill.calculate(self.spec, self.profile)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.csv"
            build_bill.write_register(path, build_bill.update_register(path, bill, self.spec, self.profile, False))
            other = {**self.profile, "gstin": VALID_GSTIN}
            with self.assertRaises(build_bill.SpecError):
                build_bill.update_register(path, {**bill, "number": "X/2"}, self.spec, other, False)

    def test_duplicate_number_refused_and_replace_corrects(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = ["gst-billing/scripts/build_bill.py", SKILLS / "gst-billing/examples/tax_invoice.json",
                    Path(tmp) / "a.pdf", "--profile", ROOT / "company/profile.example.json",
                    "--register", Path(tmp) / "r.csv", "--sample"]
            self.assertEqual(run(*args).returncode, 0)
            self.assertIn("already in the register", run(*args).stderr)
            self.assertEqual(run(*args, "--replace").returncode, 0)
            with open(Path(tmp) / "r.csv", newline="") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 2)


class Filing(unittest.TestCase):
    def test_set_off_order(self):
        cash, left, _ = prepare_return.set_off({"igst": D(100), "cgst": D(50), "sgst": D(50)},
                                               {"igst": D(130), "cgst": D(40), "sgst": D(0)})
        self.assertEqual(cash, {"igst": D(0), "cgst": D(0), "sgst": D(30)})
        self.assertEqual(sum(left.values()), D(0))

    def test_cgst_credit_never_pays_sgst(self):
        cash, left, _ = prepare_return.set_off({"igst": D(0), "cgst": D(0), "sgst": D(50)},
                                               {"igst": D(0), "cgst": D(50), "sgst": D(0)})
        self.assertEqual((cash["sgst"], left["cgst"]), (D(50), D(50)))

    def test_return_from_registers(self):
        head = build_bill.REGISTER_FIELDS
        rows = [
            ["S", "tax_invoice", "1", "2026-12-01", "A", VALID_GSTIN, "24", "9983", "x", 1, "", 18, 1000, 90, 90, 0, 1180, "", ""],
            ["S", "tax_invoice", "2", "2026-12-02", "B", "", "27", "9954", "x", 1, "", 18, 200000, 0, 0, 36000, 236000, "", ""],
            ["S", "tax_invoice", "3", "2026-12-03", "C", "", "24", "9983", "x", 1, "", 18, 5000, 450, 450, 0, 5900, "", ""],
            ["S", "credit_note", "C1", "2026-12-04", "C", "", "24", "9983", "x", 1, "", 18, 1000, 90, 90, 0, 1180, "3", "2026-12-03"],
            ["S", "tax_invoice", "4", "2027-01-03", "D", "", "24", "9983", "x", 1, "", 18, 9999, 900, 900, 0, 11799, "", ""],
        ]
        with tempfile.TemporaryDirectory() as tmp:
            sales, out = Path(tmp) / "s.csv", Path(tmp) / "o.xlsx"
            with sales.open("w", newline="") as f:
                csv.writer(f).writerows([head, *rows])
            result = run("gst-filing/scripts/prepare_return.py", "--sales", sales, "--purchases",
                         SKILLS / "gst-filing/examples/purchases.csv", "--from", "2026-12", "--home-state", "24",
                         "--out", out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("GSTR-1 due 11-01-2027 | GSTR-3B due 20-01-2027", result.stdout)
            book = load_workbook(out)
            summary = {r[0]: r[1:6] for r in book["Summary"].iter_rows(values_only=True)}
            self.assertEqual(summary["3.1(a) Sales less credit notes"], (205000, 36000, 450, 450, 36900))
            # The purchase missing from GSTR-2B gives no credit.
            self.assertEqual(summary["4(A)(5) Input credit in GSTR-2B"], (10000, 0, 900, 900, 1800))
            self.assertEqual(summary["Total cash to pay"][4], 35100)
            self.assertEqual(book["GSTR1 B2C small (7)"]["C2"].value, 4000)
            self.assertEqual(book["GSTR1 B2C large (5)"]["C2"].value, "2")
            self.assertEqual(book["GSTR1 B2B (4A)"]["C2"].value, "1")


class Planning(unittest.TestCase):
    def test_dates_and_critical_path(self):
        spec = {"start": "2027-01-01", "holidays": ["2027-01-05"], "tasks": [
            {"id": "a", "name": "A", "days": 2}, {"id": "b", "name": "B", "days": 3, "after": ["a"]},
            {"id": "c", "name": "C", "days": 1, "after": ["a"], "order_lead_days": 10}]}
        tasks, calendar = build_schedule.plan(spec)
        a, b, c = tasks
        self.assertEqual([str(d) for d in calendar], ["2027-01-01", "2027-01-02", "2027-01-04", "2027-01-06", "2027-01-07"])
        self.assertEqual((a["float"], b["float"], c["float"]), (0, 0, 2))
        self.assertEqual(str(c["order_by"]), "2026-12-25")

    def test_loop_refused(self):
        spec = {"start": "2027-01-01", "tasks": [{"id": "a", "name": "A", "days": 1, "after": ["b"]},
                                                 {"id": "b", "name": "B", "days": 1, "after": ["a"]}]}
        with self.assertRaises(SystemExit):
            build_schedule.plan(spec)


class Boq(unittest.TestCase):
    def test_example_builds_and_missing_rate_is_flagged(self):
        spec = json.loads((SKILLS / "boq/examples/boq.json").read_text())
        del spec["sections"][1]["items"][1]["rate"]
        with tempfile.TemporaryDirectory() as tmp:
            path, out = Path(tmp) / "s.json", Path(tmp) / "o.xlsx"
            path.write_text(json.dumps(spec))
            self.assertIn("RATES NEEDED: F2", run("boq/scripts/build_boq.py", path, out).stdout)
            self.assertEqual(load_workbook(out).sheetnames, ["Summary", "BOQ", "Measurements", "RA Bill"])


class Documents(unittest.TestCase):
    profile = json.loads((ROOT / "company/profile.example.json").read_text())

    @staticmethod
    def fake_spec(name, template, with_optional):
        """Made-up values for every field, following the template's own description of itself."""
        tables = {b["table"]: b for b in build_document.tables(template["blocks"])}
        lists = set(re.findall(r'"@(\w+)"', json.dumps(template)))
        spec = {"template": name, "number": "T/1", "date": "2026-12-22", "party": {"name": "P", "address": "A"}}
        fields = {**template["required"], **(template.get("optional", {}) if with_optional else {})}
        for field in fields:
            if field in tables:
                spec[field] = [{c["key"]: 100 if c.get("type") else "x" for c in tables[field]["columns"]
                                if not {"product", "percent_of"} & set(c)}]
            elif field in lists:
                spec[field] = ["one", "two"]
            else:
                spec[field] = 18 if field in ("gst_rate", *template.get("money", [])) else "value"
        return spec

    def test_every_template_builds_with_and_without_optional_fields(self):
        for path in build_document.TEMPLATES.glob("*.json"):
            template = json.loads(path.read_text(encoding="utf-8"))
            for with_optional in (True, False):
                with self.subTest(path.stem, optional=with_optional), tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp) / "d.pdf"
                    build_document.render(self.fake_spec(path.stem, template, with_optional), self.profile, ROOT, out)
                    self.assertGreater(out.stat().st_size, 1000)

    def test_templates_only_use_fields_they_declare(self):
        for path in build_document.TEMPLATES.glob("*.json"):
            with self.subTest(path.stem):
                template = json.loads(path.read_text(encoding="utf-8"))
                money = template.get("money", [])
                declared = {*template["required"], *template.get("optional", {}), *build_document.SUPPLIED,
                            *(f"{m}_words" for m in money)}
                text = json.dumps(template["blocks"])
                used = set(re.findall(r"\{(\w+)\}", text)) | set(re.findall(r'"@(\w+)"', text))
                used |= {b["table"] for b in build_document.tables(template["blocks"])}
                self.assertEqual(used - declared, set())
                self.assertEqual(set(template["required"]) - used, set(), "required but never printed")

    def test_missing_fields_and_bad_percentages_are_refused(self):
        spec = json.loads((SKILLS / "company-documents/examples/fee_proposal.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "d.pdf"
            with self.assertRaisesRegex(build_document.SpecError, "fee"):
                build_document.render({k: v for k, v in spec.items() if k != "fee"}, self.profile, ROOT, out)
            spec["stages"][0]["percent"] = 10
            with self.assertRaisesRegex(build_document.SpecError, "add up to 90"):
                build_document.render(spec, self.profile, ROOT, out)

    def test_unprintable_letters_are_refused(self):
        with self.assertRaisesRegex(ValueError, "cannot print"):
            house.Page(self.profile, ROOT).text("નમસ્તે")

    def test_company_font_and_rupee_sign_in_pdf_and_excel(self):
        page = house.Page(self.profile, ROOT)
        fonts = {c: f.fontName for f in page.text("**Total** ₹ 5").frags for c in f.text}
        self.assertEqual((fonts["T"], fonts["₹"], fonts["5"]), ("House-Bold", "HouseSymbol", "House"))
        self.assertEqual({c: f.fontName for f in page.text("**₹5**").frags for c in f.text},
                         {"₹": "HouseSymbol-Bold", "5": "House-Bold"})
        self.assertEqual(house.workbook().active["A1"].font.name, house.TOKENS["font"])


class Slides(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        Image.new("RGB", (400, 150), "red").save(self.tmp / "logo.png")
        self.profile = {**json.loads((ROOT / "company/profile.example.json").read_text()), "logo_path": "logo.png"}
        self.spec = json.loads((SKILLS / "presentations/examples/client_presentation.json").read_text())

    def build(self, spec):
        out = self.tmp / "deck.pptx"
        build_deck.Deck(spec, self.profile, self.tmp, self.tmp).build(out)
        return Presentation(out)

    def test_example_uses_every_layout_and_opens(self):
        self.assertEqual({s["layout"] for s in self.spec["slides"]}, set(build_deck.LAYOUTS))
        deck = self.build(self.spec)
        self.assertEqual(len(deck.slides), len(self.spec["slides"]))
        self.assertAlmostEqual(deck.slide_width / deck.slide_height, 16 / 9, places=2)

    def test_project_name_comes_from_the_deck_only(self):
        self.spec["project"] = "Second Project"
        deck = self.build(self.spec)
        names = [s.text_frame.text for layout in deck.slide_layouts for s in layout.shapes if s.has_text_frame]
        self.assertTrue(any("Second Project" in n for n in names))
        self.assertFalse(any("Lake House" in n for n in names))

    def test_pictures_are_cropped_not_stretched_and_drawings_are_whole(self):
        for layout in ("view", "drawing"):
            slide = self.build({"project": "P", "slides": [
                {"layout": layout, "title": "T", "image": "logo.png"}]}).slides[0]
            image = next(s for s in slide.shapes if s.shape_type == 13)
            shown = (400 * (1 - image.crop_left - image.crop_right)) / (150 * (1 - image.crop_top - image.crop_bottom))
            self.assertAlmostEqual(image.width / image.height, shown, places=2)
            self.assertEqual(image.crop_left > 0, layout == "view")

    def test_crowded_slides_are_refused(self):
        for points in (["short"] * 7, ["many words " * 80] * 3):
            with self.assertRaises(build_deck.DeckError):
                self.build({"project": "P", "slides": [{"layout": "gallery", "title": "T", "images": [{"image": ""}],
                                                        "points": points}]})

    def test_standard_prints(self):
        out = self.tmp / "standard.pdf"
        done = run("design-language/scripts/build_standard.py", out, "--profile", ROOT / "company/profile.example.json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(out.exists())


class Structure(unittest.TestCase):
    """Holds for every skill and agent added later, so mistakes show up before merging."""

    @staticmethod
    def front_matter(path):
        text = path.read_text(encoding="utf-8")
        _, head, body = text.split("---\n", 2)
        return head, body

    def test_skills(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for folder in (p for p in SKILLS.iterdir() if p.is_dir()):
            with self.subTest(folder.name):
                head, body = self.front_matter(folder / "SKILL.md")
                self.assertIn(f"name: {folder.name}\n", head)
                self.assertRegex(head, r"description: \S")
                self.assertTrue(body.strip())
                self.assertIn(f"`{folder.name}`", readme, "add the skill to the README table")

    def test_agents_use_skills_that_exist(self):
        for path in (ROOT / ".claude/agents").glob("*.md"):
            with self.subTest(path.stem):
                head, _ = self.front_matter(path)
                self.assertIn(f"name: {path.stem}\n", head)
                for skill in re.findall(r"^  - (\S+)$", head, re.M):
                    self.assertTrue((SKILLS / skill / "SKILL.md").exists(), f"unknown skill {skill}")


if __name__ == "__main__":
    unittest.main()
