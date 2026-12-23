"""Regression tests for portable catalog and disabled workflow integration."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scs_design import __main__ as package

REVISION = "a" * 40


class Portability(unittest.TestCase):
    def test_catalog_covers_all_canonical_skills(self):
        result = package.validate()
        self.assertEqual(result["skills"], len(list(package.SKILLS.glob("*/SKILL.md"))))
        self.assertGreaterEqual(result["workflows"], 6)
        self.assertTrue(result["valid"])

    def test_manifest_export_starts_disabled_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "catalog"
            self.assertEqual(package.export_lucyos(out, REVISION)["created"], package.validate()["skills"])
            self.assertEqual(package.export_lucyos(out, REVISION)["created"], 0)
            for p in out.glob("*.manifest.json"):
                data = json.loads(p.read_text())
                self.assertFalse(data["enabled"])
                self.assertEqual(data["lifecycle_state"], "DISCOVERED")
                self.assertTrue(data["skill_id"].startswith("scs-design."))
                self.assertIn(REVISION, data["references"][0])
                self.assertNotIn("health_command", data)
                self.assertTrue(data["approval_rule"]["draft_only"])
            with self.assertRaisesRegex(ValueError, "overwrite"):
                package.export_lucyos(out, "b" * 40)

    def test_export_refuses_malformed_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "commit SHA"):
                package.export_lucyos(Path(tmp) / "out", "main")
            self.assertFalse((Path(tmp) / "out").exists())

    def test_export_refuses_symlinked_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            out = tmp / "out"
            out.mkdir()
            name = package.catalog()["skills"][0]["id"] + ".manifest.json"
            target = tmp / "private"
            target.write_text("untouched")
            (out / name).symlink_to(target)
            with self.assertRaisesRegex(ValueError, "overwrite"):
                package.export_lucyos(out, REVISION)
            self.assertEqual(target.read_text(), "untouched")

    def test_workflow_proposal_is_scoped_and_idempotent(self):
        a = package.plan("project.weekly-review", "company-a", "p1", "2027-W01", REVISION)
        b = package.plan("project.weekly-review", "company-a", "p1", "2027-W01", "b" * 40)
        c = package.plan("project.weekly-review", "company-b", "p1", "2027-W01", REVISION)
        self.assertFalse(a["enabled"])
        self.assertEqual(a["mode"], "draft-only")
        self.assertEqual(a["idempotency_key"], b["idempotency_key"])
        self.assertNotEqual(a["idempotency_key"], c["idempotency_key"])
        self.assertNotEqual(a["idempotency_key"], package.plan("project.weekly-review", "company-a", "p2", "2027-W01", REVISION)["idempotency_key"])

    def test_workflow_rejects_missing_or_invalid_scope(self):
        for company, project, key in [("company-a", None, "week"), ("../private", "p1", "week"), ("company-a", "p1", "a/b")]:
            with self.assertRaises(ValueError):
                package.plan("project.weekly-review", company, project, key, REVISION)
        with self.assertRaisesRegex(ValueError, "prohibit"):
            package.plan("finance.gst-working-papers", "company-a", "p1", "period", REVISION)

    def test_finance_registration_is_required_and_isolates_key(self):
        with self.assertRaisesRegex(ValueError, "registration ID"):
            package.plan("finance.gst-working-papers", "company-a", None, "2027-01", REVISION)
        a = package.plan("finance.gst-working-papers", "company-a", None, "2027-01", REVISION, "reg-a")
        b = package.plan("finance.gst-working-papers", "company-a", None, "2027-01", REVISION, "reg-b")
        self.assertNotEqual(a["idempotency_key"], b["idempotency_key"])
        self.assertEqual(a["registration_id"], "reg-a")

    def test_prohibited_live_flags_fail_validation(self):
        c = package.catalog()
        billing = next(s for s in c["skills"] if s["source"] == "gst-billing")
        billing["adapter_contract"]["args"].extend(["--register", "{live_register}"])
        with patch.object(package, "catalog", return_value=c):
            with self.assertRaisesRegex(ValueError, "prohibited"):
                package.validate()


@unittest.skipUnless(os.environ.get("LUCYOS_COMPAT_ROOT"), "set LUCYOS_COMPAT_ROOT to test a reviewed LucyOS checkout")
class NativeLucyOS(unittest.TestCase):
    def test_real_native_registry_ingests_disabled_candidates(self):
        lucy_root = Path(os.environ["LUCYOS_COMPAT_ROOT"]).resolve()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            catalog_root = tmp / "skills" / "catalog"
            package.export_lucyos(catalog_root / "business" / "scs-design", REVISION)
            env = dict(os.environ)
            env.pop("AION_DB", None)
            env["AION_HOME"] = str(tmp / "aion-home")
            env["PYTHONPATH"] = str(lucy_root)
            code = """
import sys
from pathlib import Path
from aion_core import skills
root = Path(sys.argv[1])
skills.catalog_root = lambda: root
assert skills.validate_catalog() == [], skills.validate_catalog()
first = skills.sync_catalog()
assert first['added'] == first['catalog'] == int(sys.argv[2]), first
second = skills.sync_catalog()
assert second['added'] == 0 and second['skipped'] == int(sys.argv[2]), second
rows = skills.all_skills()
assert len(rows) == int(sys.argv[2]), len(rows)
assert all(r['skill_id'].startswith('scs-design.') and not r['enabled'] and r['lifecycle_state'] == 'DISCOVERED' for r in rows)
assert all(r['source_manifest'] for r in rows)
assert skills.validate_registry() == []
"""
            result = subprocess.run([sys.executable, "-c", code, str(catalog_root), str(package.validate()["skills"])],
                                    env=env, cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
