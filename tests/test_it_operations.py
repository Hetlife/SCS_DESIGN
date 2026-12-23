"""IT operations candidate contract; synthetic data only."""
import unittest

from scs_design import __main__ as package


class ITOperations(unittest.TestCase):
    def test_draft_only_it_candidate(self):
        package.validate()
        s = next(s for s in package.catalog()["skills"] if s["source"] == "it-operations")
        self.assertEqual(s["agent"], "it-manager")
        self.assertEqual(s["data"], "CONFIDENTIAL")
        self.assertEqual(s["adapter_contract"], {"kind": "sop", "status": "adapter-required"})
        manifest = package.native_manifest(s, package.catalog()["version"], "a" * 40)
        self.assertFalse(manifest["enabled"])
        self.assertEqual(manifest["lifecycle_state"], "DISCOVERED")
        self.assertEqual(manifest["permissions"], ["read_scoped_input", "write_private_draft"])
        self.assertTrue(manifest["approval_rule"]["draft_only"])

    def test_agent_references_canonical_skill(self):
        agent = (package.AGENTS / "it-manager.md").read_text(encoding="utf-8")
        skill = (package.SKILLS / "it-operations" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("  - it-operations", agent)
        self.assertLess(len(skill.splitlines()), 100)
        self.assertIn("name: it-operations", skill)
