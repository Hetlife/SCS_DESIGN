"""One job through LucyOS. The full run needs LUCYOS_COMPAT_ROOT, a reviewed LucyOS checkout; it uses a throwaway AION_HOME."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scs_design import lucy
from scs_design.lucy import gate

SKILLS = lucy.ROOT / ".claude" / "skills"
SCHEDULE = SKILLS / "project-planning" / "examples" / "schedule.json"


class JobCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.private = Path(tmp.name).resolve() / "private"

    def job(self, name="site-a-plan", example=SCHEDULE, **changes):
        folder = self.private / "jobs" / name
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(example, folder / "input.json")
        data = {"job": name, "kind": "schedule", "project": "site-a", "date": "2027-01-04", "maker": "claude", **changes}
        (folder / "job.json").write_text(json.dumps(data))
        return lucy.Job(folder)

    def built(self):
        job = self.job()
        job.note(pinned=job.digest(), tasks={"check": "TASK-C", "release": "TASK-R"})
        lucy.build(job, job.digest())
        return job

    def answer(self, job):
        """Stands in for the AI that reads the file."""
        path = job.outbox / gate.DRAFT / job.file
        record = gate.load(path)
        record["review"]["pages_read"] = gate.read(path)[1]
        for a in record["review"]["answers"].values():
            a.update(result="pass", note="Synthetic test answer")
        gate.save(path, record)


class Jobs(JobCase):
    def test_trial_leaves_nothing_behind(self):
        self.assertIn("passes", lucy.check(self.job()))
        self.assertFalse((self.private / "outbox").exists())

    def test_boq_needs_sources_before_it_can_be_queued(self):
        boq = SKILLS / "boq" / "examples" / "boq.json"
        with self.assertRaisesRegex(gate.GateError, "No source yet"):
            lucy.check(self.job("room-boq", boq, kind="boq", gst_basis="18% as given in the sample input"))
        sources = [{"kind": "quote", "from": "Sample rate list", "amounts": ["7000", "1200", "8500"]}]
        job = self.job("room-boq", boq, kind="boq", gst_basis="18% as given in the sample input", sources=sources)
        self.assertIn("passes", lucy.check(job))

    def test_bad_jobs_are_refused(self):
        for bad in ({"kind": "invoice"}, {"project": "../x"}, {"project": "Mr A B"}, {"date": "2027-02-30"},
                    {"revision": True}, {"extra": 1}):
            with self.subTest(bad), self.assertRaises(lucy.JobError):
                self.job(**bad)

    def test_jobs_inside_the_repo_are_refused(self):
        with self.assertRaisesRegex(lucy.JobError, "outside this repo"):
            lucy.Job(lucy.ROOT / "jobs" / "x-job")

    def test_changed_input_is_not_built(self):
        job = self.job()
        pinned = job.digest()
        (job.folder / "input.json").write_text("{}")
        with self.assertRaisesRegex(lucy.JobError, "changed after"):
            lucy.build(job, pinned)

    def test_changed_file_is_refused(self):
        job = self.built()
        self.assertIn("already built", lucy.build(job, job.digest()))
        with (job.outbox / gate.DRAFT / job.file).open("ab") as f:
            f.write(b"x")
        with self.assertRaisesRegex(lucy.JobError, "changed after it was built"):
            lucy.verify(job, "build")

    def test_release_needs_the_owners_yes_for_this_file(self):
        job = self.built()
        with self.assertRaisesRegex(lucy.JobError, "not been checked"):
            lucy.release(job, "aion")
        self.answer(job)
        path = gate.review(job.at(gate.DRAFT), "chatgpt")
        with self.assertRaisesRegex(lucy.JobError, "not closed"):
            lucy.verify(job, "check")
        job.note(approval_id="A-101")
        ask = lucy.action(job, path)
        for answer in ((ask, "PENDING"), (ask, "DENIED"), ("Release something else", "APPROVED")):
            with self.subTest(answer), patch.object(lucy, "state", return_value=answer), self.assertRaises(lucy.JobError):
                lucy.release(job, "aion")
        self.assertTrue(path.exists())
        with patch.object(lucy, "state", return_value=(ask, "APPROVED")):
            lucy.release(job, "aion")
        self.assertIn("3-approved", lucy.verify(job, "release"))


@unittest.skipUnless(os.environ.get("LUCYOS_COMPAT_ROOT"), "set LUCYOS_COMPAT_ROOT to test a reviewed LucyOS checkout")
class RealLucyOS(JobCase):
    def setUp(self):
        super().setUp()
        self.program = Path(os.environ["LUCYOS_COMPAT_ROOT"]).resolve() / "aion"
        env = {**os.environ, "AION_HOME": str(self.private.parent / "aion-home")}
        env.pop("AION_DB", None)
        change = patch.dict(os.environ, env, clear=True)
        change.start()
        self.addCleanup(change.stop)
        self.aion("init")

    def aion(self, *args):
        return lucy.aion(self.program, *args)

    def run_step(self, step, job, *args):
        done = subprocess.run([sys.executable, "-m", "scs_design.lucy", step, str(job.folder), "--aion", str(self.program), *args],
                              cwd=lucy.ROOT, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def states(self, job):
        return [lucy.state(self.program, t)[1] for t in job.receipt()["tasks"].values()]

    def to_owner(self):
        job = self.job()
        self.assertIn("APPLIED", self.run_step("submit", job))
        self.assertIn("ALREADY_APPLIED", self.run_step("submit", job))
        self.aion("work", "--max", "5")
        self.assertEqual(self.states(job), ["DONE", "NEEDS_REVIEW", "READY"])
        self.answer(job)
        self.run_step("reviewed", job, "--by", "chatgpt")
        self.run_step("reviewed", job, "--by", "chatgpt")
        self.assertEqual(self.aion("approvals").count("ACTION:"), 1)
        self.aion("work", "--max", "5")
        self.assertEqual(self.states(job), ["DONE", "DONE", "NEEDS_APPROVAL"])
        self.assertTrue(job.at(gate.CHECKED))
        return job

    def test_owner_says_yes(self):
        job = self.to_owner()
        self.aion("approve", job.receipt()["approval_id"])
        self.aion("work", "--max", "5")
        self.assertEqual(self.states(job), ["DONE", "DONE", "DONE"])
        self.assertIn(job.receipt()["approval_id"], gate.load(job.at(gate.APPROVED))["approval"]["words"])

    def test_owner_says_no(self):
        job = self.to_owner()
        self.aion("deny", job.receipt()["approval_id"])
        self.aion("work", "--max", "5")
        self.assertEqual(self.states(job), ["DONE", "DONE", "CANCELLED"])
        self.assertIsNone(job.at(gate.APPROVED))


if __name__ == "__main__":
    unittest.main()
