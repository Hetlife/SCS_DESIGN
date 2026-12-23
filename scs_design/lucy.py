#!/usr/bin/env python3
"""Run one company job through LucyOS: make the file, check it, ask the owner, release it.

    python -m scs_design.lucy check    JOB_FOLDER                    make and check a trial copy; queue nothing
    python -m scs_design.lucy submit   JOB_FOLDER --aion PATH/aion   put the job in the LucyOS queue
    python -m scs_design.lucy reviewed JOB_FOLDER --aion PATH/aion --by chatgpt
                                                                     close the AI check and ask the owner in LucyOS

LucyOS runs `build`, `verify` and `release` itself. It owns the queue, retries and approvals; this file has none.
How it fits together: docs/LUCYOS_AUTOMATION.md.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gate"))
import gate  # noqa: E402

# Kinds of job that may run. The other builders only make SAMPLE files unattended, so they are not here yet.
KINDS = {"schedule": "project-planning", "boq": "boq"}
FIELDS = {"job", "kind", "project", "date", "maker"}
OPTIONAL = {"revision", "as_of", "sources", "claims", "gst_basis"}
NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,47}")
STEPS = ("build", "check", "release")
TIMEOUT = 120


class JobError(Exception):
    pass


# The job folder: PRIVATE/jobs/NAME/ with job.json and input.json. Files go to PRIVATE/outbox/ ------------------
class Job:
    def __init__(self, folder):
        self.folder = Path(os.path.abspath(folder))
        resolved = self.folder.resolve()
        if self.folder.parent.name != "jobs":
            raise JobError("the job folder must be PRIVATE_FOLDER/jobs/JOB_NAME")
        if resolved == ROOT or ROOT in resolved.parents:
            raise JobError("keep jobs outside this repo; they hold client data")
        for name in ("job.json", "input.json"):
            path = self.folder / name
            if path.is_symlink() or not path.is_file():
                raise JobError(f"{name} is missing or is a link")
        self.data = json.loads((self.folder / "job.json").read_text(encoding="utf-8"))
        self.validate()
        d = self.data
        self.name, self.revision = d["job"], d.get("revision", 0)
        self.file = f"{d['date']}_{d['project'].upper()}_{d['kind'].upper()}_R{self.revision}.xlsx"
        self.plan_id = f"PLAN-SCS-{self.name.upper()}-R{self.revision}"
        self.outbox = self.folder.parent.parent / "outbox"

    def validate(self):
        d = self.data
        if not isinstance(d, dict) or not FIELDS <= set(d) <= FIELDS | OPTIONAL:
            raise JobError(f"job.json needs {', '.join(sorted(FIELDS))}; it may also have {', '.join(sorted(OPTIONAL))}")
        for field in ("job", "project", "maker"):
            if not isinstance(d[field], str) or not NAME.fullmatch(d[field].lower()):
                raise JobError(f"{field}: use letters, numbers and dashes. No client names; LucyOS shows this on the phone")
        if d["job"] != self.folder.name:
            raise JobError(f"the folder must have the job's name, {d['job']}")
        if d["kind"] not in KINDS:
            raise JobError(f"kind must be one of {', '.join(KINDS)}")
        if type(d.get("revision", 0)) is not int or not 0 <= d.get("revision", 0) < 1000:
            raise JobError("revision must be a whole number from 0")
        try:
            for field in ("date", "as_of"):
                if field in d and date.fromisoformat(d[field]).isoformat() != d[field]:
                    raise ValueError
        except (TypeError, ValueError):
            raise JobError("dates must be real and written YYYY-MM-DD") from None

    def digest(self):
        """Fingerprint of both input files, so nothing changes between queueing and building."""
        both = b"\0".join((self.folder / n).read_bytes() for n in ("job.json", "input.json"))
        return hashlib.sha256(both).hexdigest()

    @property
    def receipt_path(self):
        return self.folder / f"lucy-R{self.revision}.json"

    def receipt(self):
        return json.loads(self.receipt_path.read_text(encoding="utf-8")) if self.receipt_path.exists() else {}

    def note(self, **values):
        fresh = self.receipt_path.with_suffix(".tmp")
        fresh.write_text(json.dumps({**self.receipt(), **values}, indent=2) + "\n", encoding="utf-8")
        fresh.replace(self.receipt_path)

    def at(self, stage):
        """The file in this stage, only if it is still exactly the file that was built."""
        path = self.outbox / stage / self.file
        if not path.is_file() or not gate.record_path(path).is_file():
            return None
        if not gate.digest(path) == gate.load(path)["sha256"] == self.receipt().get("sha256"):
            raise JobError(f"{self.file} was changed after it was built. Raise the revision")
        return path


# Making the file ------------------------------------------------------------------------------------------------
def make(job, outbox):
    """Build the draft, attach the sources given in job.json, and run the computer check."""
    catalog = json.loads((ROOT / "catalog" / "skills.json").read_text(encoding="utf-8"))["skills"]
    contract = next(s for s in catalog if s["source"] == KINDS[job.data["kind"]])["adapter_contract"]
    path = outbox / gate.DRAFT / job.file
    path.parent.mkdir(parents=True, exist_ok=True)
    values = {"spec": job.folder / "input.json", "output": path, "as_of": job.data.get("as_of", job.data["date"])}
    argv = [sys.executable, str(ROOT / contract["script"]), *(a.format(**values) for a in contract["args"])]
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "SYSTEMROOT") if k in os.environ}
    done = subprocess.run(argv, cwd=job.folder, env=env, capture_output=True, text=True, timeout=TIMEOUT)
    if done.returncode:
        raise JobError(f"the {job.data['kind']} could not be made: {(done.stderr or done.stdout).strip()[-600:]}")
    gate.start(path, job.data["maker"].lower())
    for s in job.data.get("sources", []):
        gate.source(path, s["kind"], s["from"], s["amounts"])
    record = gate.load(path)
    record["gst_basis"] = job.data.get("gst_basis", "")
    for claim in record["claims"]:
        claim["source"] = job.data.get("claims", {}).get(claim["word"], "")
    gate.save(path, record)
    gate.must_pass(path, record)
    return path


def check(job):
    with tempfile.TemporaryDirectory() as tmp:
        make(job, Path(tmp))
    return f"{job.file} can be made and passes the computer check"


def build(job, pinned):
    if job.digest() != pinned:
        raise JobError("job.json or input.json changed after the job was queued. Raise the revision and submit again")
    if job.receipt().get("sha256") and any(job.at(s) for s in gate.STAGES[:3]):
        return f"{job.file} was already built"
    path = make(job, job.outbox)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    job.note(sha256=gate.digest(path), scs_design_commit=commit)
    return f"{job.file} built, sha256 {gate.digest(path)[:12]}"


def verify(job, stage):
    """Independent proof for LucyOS that a step really happened."""
    wanted = {"build": gate.STAGES[:3], "check": gate.STAGES[1:3], "release": (gate.APPROVED,)}[stage]
    path = next((p for p in map(job.at, wanted) if p), None)
    if not path:
        raise JobError(f"{job.file} is not in {' or '.join(wanted)}")
    record = gate.load(path)
    gate.must_pass(path, record)
    if stage != "build" and not (record["review"].get("by") and job.receipt().get("approval_id")):
        raise JobError("the AI check is not closed. Use `reviewed`, which also asks the owner")
    if stage == "release" and not record["approval"]:
        raise JobError("no approval on record")
    return f"{job.file} is in {path.parent.name} and unchanged"


# Talking to LucyOS, only through its own command line ----------------------------------------------------------------
def aion(program, *args):
    done = subprocess.run([str(program), *map(str, args)], capture_output=True, text=True, timeout=TIMEOUT)
    if done.returncode:
        raise JobError(f"LucyOS refused `aion {args[0]}`: {(done.stderr or done.stdout).strip()[-600:]}")
    return done.stdout


def state(program, ref):
    """First line and status of a LucyOS task or approval."""
    text = aion(program, "why", ref)
    found = re.search(r"^Status: (\w+)$", text, re.M)
    if not text.startswith(f"{ref} — ") or not found:
        raise JobError(f"LucyOS has no {ref}")
    return text.splitlines()[0].split(" — ", 1)[1], found[1]


def python():
    """LucyOS only runs a program that is called python3."""
    here = Path(sys.executable)
    program = here if here.name == "python3" else here.with_name("python3")
    if not program.exists():
        raise JobError(f"no python3 next to {here}")
    return program


def plan(job, program):
    """The job as a normal LucyOS plan: two free steps, and one check by a strong AI in between."""
    def command(*args):
        return shlex.join([str(python()), str(ROOT / "scs_design" / "lucy.py"), args[0], str(job.folder), *args[1:]])
    what = f"{job.data['kind']} {job.name} R{job.revision}"
    return {
        "plan_id": job.plan_id, "project": f"scs-{job.data['project'].lower()}",
        "objective": f"Make, check and release the {what}",
        "bottleneck": "the file needs an AI check and the owner's yes",
        "success": f"{job.file} is in 3-approved",
        "steps": [
            {"id": "build", "title": f"Make the {what}", "kind": "file_write", "model_class": "DET",
             "exec_command": command("build", "--pinned", job.digest()),
             "validation_command": command("verify", "--stage", "build")},
            {"id": "check", "title": f"AI check of the {what}", "kind": "finance_reason", "model_class": "C",
             "depends_on": ["build"],
             "prompt": f"Do step 4 of {ROOT / 'gate' / 'README.md'} for {job.outbox / gate.DRAFT / job.file}. Then run: "
                       + command("reviewed", "--aion", str(program), "--by", "YOUR_NAME"),
             "validation_command": command("verify", "--stage", "check")},
            {"id": "release", "title": f"Release the {what}", "kind": "file_write", "model_class": "DET",
             "depends_on": ["check"],
             "exec_command": command("release", "--aion", str(program)),
             "validation_command": command("verify", "--stage", "release")},
        ],
    }


def submit(job, program):
    pinned = job.digest()
    old = job.receipt()
    if old and old["pinned"] != pinned:
        raise JobError("this revision was already queued with other inputs. Raise the revision")
    if not old:
        check(job)
        job.note(pinned=pinned, plan_id=job.plan_id)
    path = job.folder / f"plan-R{job.revision}.json"
    path.write_text(json.dumps(plan(job, program), indent=2) + "\n", encoding="utf-8")
    aion(program, "plan", "check", path)
    result = json.loads(aion(program, "plan", "apply", path))
    if len(result["tasks"]) != len(STEPS):
        raise JobError(f"LucyOS has {len(result['tasks'])} steps for {job.plan_id}, not {len(STEPS)}")
    job.note(tasks=dict(zip(STEPS, result["tasks"])))
    return f"{job.plan_id}: {result['status']}"


def action(job, path):
    """What the owner says yes to. The fingerprint ties the approval to this exact file."""
    return f"Release {job.file} (sha256 {gate.digest(path)[:12]})"


def reviewed(job, program, by):
    tasks = job.receipt().get("tasks")
    if not tasks:
        raise JobError("this job is not in the LucyOS queue")
    path = job.at(gate.CHECKED) or gate.review(job.at(gate.DRAFT) or job.outbox / gate.DRAFT / job.file, by.lower())
    review = gate.load(path)["review"]
    ask = action(job, path)
    if not job.receipt().get("approval_id"):
        # Look first, so that running this twice never asks the owner twice.
        cards = re.findall(r"^APPROVAL (A-\d+)\n\nACTION: (.*)$", aion(program, "approvals"), re.M)
        found = next((i for i, text in cards if text == ask), None)
        if not found:
            other = "" if review["second_reader"] else " The same AI made and checked it, so read it with more care."
            card = aion(program, "approval-add", ask, "--task-id", tasks["release"],
                        "--why", f"Nothing leaves the company without your yes. Checked by {review['by']}.{other}",
                        "--cost", "none", "--max-downside", "a wrong file is marked ready to send",
                        "--expected-benefit", "the file is ready for you to send",
                        "--reversibility", "reversible until you send the file", "--prepared", str(path),
                        "--resumes", "move the file to 3-approved; nothing is sent")
            found = re.search(r"^APPROVAL (A-\d+)$", card, re.M)[1]
        job.note(approval_id=found)
    # A worker that is running this step closes it itself; anyone else closes it here.
    if state(program, tasks["check"])[1] not in ("RUNNING", "CLAIMED", "DONE"):
        aion(program, "task-done", tasks["check"], "--evidence", f"AI check by {review['by']}; {verify(job, 'check')}")
    return f"Waiting for the owner: {job.receipt()['approval_id']}"


def release(job, program):
    """Record LucyOS's own decision on the file. This never decides anything."""
    if job.at(gate.APPROVED):
        return verify(job, "release")
    path, approval = job.at(gate.CHECKED), job.receipt().get("approval_id")
    if not path or not approval:
        raise JobError("the file has not been checked and shown to the owner")
    asked, answer = state(program, approval)
    if asked != action(job, path):
        raise JobError(f"{approval} is for something else")
    if answer != "APPROVED":
        raise JobError(f"{approval} is {answer}, not approved")
    gate.approve(path, "owner", f"LucyOS approval {approval}")
    return f"{job.file} is approved and ready for the owner to send"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("check", "submit", "reviewed", "build", "verify", "release"))
    ap.add_argument("folder", type=Path)
    ap.add_argument("--aion", type=Path, help="the aion program of LucyOS")
    ap.add_argument("--by", help="which AI did the check")
    ap.add_argument("--pinned", help=argparse.SUPPRESS)
    ap.add_argument("--stage", choices=STEPS, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    needs = {"submit": ["aion"], "reviewed": ["aion", "by"], "release": ["aion"], "build": ["pinned"], "verify": ["stage"]}
    for name in needs.get(args.step, []):
        if not getattr(args, name):
            ap.error(f"{args.step} needs --{name}")
    try:
        job = Job(args.folder)
        extra = [getattr(args, n) if n != "aion" else args.aion.resolve() for n in needs.get(args.step, [])]
        print(globals()[args.step](job, *extra))
    except (JobError, gate.GateError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as err:
        sys.exit(f"STOP: {err}")


if __name__ == "__main__":
    main()
