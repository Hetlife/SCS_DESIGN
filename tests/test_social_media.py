"""Social media calendar; made-up data only."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

SKILL = Path(__file__).resolve().parent.parent / ".claude/skills/social-media"
sys.path.insert(0, str(SKILL / "scripts"))
import build_calendar  # noqa: E402

EXAMPLE = json.loads((SKILL / "examples/calendar.json").read_text(encoding="utf-8"))


class SocialMedia(unittest.TestCase):
    def setUp(self):
        self.spec = copy.deepcopy(EXAMPLE)
        self.post = self.spec["posts"][0]

    def blocked(self, **changes):
        return " ".join(build_calendar.blockers({**self.post, **changes}))

    def test_example_builds_and_reports_blocked_and_late(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "o.xlsx"
            result = subprocess.run([sys.executable, str(SKILL / "scripts/build_calendar.py"),
                                     str(SKILL / "examples/calendar.json"), str(out), "--as-of", "2027-02-20"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("P2: Client's written permission", result.stdout)
            self.assertIn("P1 (Writer, due 16-02-2027)", result.stdout)
            book = load_workbook(out)
            self.assertEqual(book.sheetnames, ["Plan", "Calendar", "Scripts", "Shoots", "Numbers"])
            self.assertEqual(book["Calendar"].max_row, 5)
            self.assertEqual(book["Numbers"].max_row, 6)  # P1 goes to two platforms

    def test_dates_move_with_the_launch(self):
        self.spec["launch"] = "2027-03-08"
        _, posts, shoots = build_calendar.plan(self.spec)
        self.assertEqual([str(p["date"]) for p in posts], ["2027-03-08", "2027-03-11"])
        self.assertEqual(str(shoots[0]["date"]), "2027-02-26")

    def test_each_declaration_needs_its_proof(self):
        self.assertEqual(self.blocked(), "")
        self.assertIn("permission", self.blocked(project="Lake House"))
        self.assertIn("Consent", self.blocked(people_consent=""))
        self.assertIn("say render", self.blocked(image="render"))
        self.assertIn("say AI", self.blocked(image="ai", caption="We said it again."))
        self.assertIn("source", self.blocked(image="reference"))
        self.assertIn("RERA", self.blocked(property=True, rera="SAMPLE-1"))
        self.assertIn("not cleared", self.blocked(boost=True))
        self.assertIn("brackets", self.blocked(words=["I am [name]"]))
        self.assertIn("hashtags", self.blocked(hashtags=[f"#a{n}" for n in range(6)]))
        self.assertIn("Wording", self.blocked(caption="A seamless home."))

    def test_paid_label_must_be_an_allowed_one(self):
        self.assertIn("label", self.blocked(paid=True))
        self.assertIn("label", self.blocked(paid=True, caption="#adorable tiles"))
        self.assertEqual(self.blocked(paid=True, caption="#Ad Tiles from a maker who paid us."), "")

    def test_blocked_post_cannot_be_approved(self):
        self.spec["posts"][1]["status"] = "approved"
        with self.assertRaisesRegex(SystemExit, "blocked"):
            build_calendar.plan(self.spec)

    def test_late_shoot_and_double_booking_are_refused(self):
        self.spec["shoots"][0]["day"] = -5
        with self.assertRaisesRegex(SystemExit, "no time"):
            build_calendar.plan(self.spec)
        self.spec["shoots"][0]["day"] = -10
        self.spec["posts"][1]["day"] = 0
        with self.assertRaisesRegex(SystemExit, "same time"):
            build_calendar.plan(self.spec)


if __name__ == "__main__":
    unittest.main()
