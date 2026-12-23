"""Local, stdlib-only metadata commands. No network, subprocess, DB or execution."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".claude" / "skills"
AGENTS = ROOT / ".claude" / "agents"
REPO = "https://github.com/Hetlife/SCS_DESIGN"
ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,79}$")
SCOPE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$")
REVISION = re.compile(r"^[0-9a-f]{40}$")
KEY = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def catalog():
    return read_json(ROOT / "catalog" / "skills.json")


def workflows():
    return read_json(ROOT / "automations" / "workflows.json")["workflows"]


def validate():
    c = catalog()
    if c["schema_version"] != 1 or c["package_id"] != "scs-design":
        raise ValueError("Unsupported package")
    if not re.fullmatch(r"\d+\.\d+\.\d+", c["version"]):
        raise ValueError("Invalid package version")
    skills = c["skills"]
    ids, sources, actions = set(), set(), set()
    for s in skills:
        sid, source = s["id"], s["source"]
        if not ID.fullmatch(sid) or sid != "scs-design." + source or sid in ids:
            raise ValueError(f"Invalid/duplicate skill id: {sid}")
        if not re.fullmatch(r"[a-z0-9-]+", source) or source in sources:
            raise ValueError(f"Invalid/duplicate source: {source}")
        if not (SKILLS / source / "SKILL.md").is_file():
            raise ValueError(f"Missing skill source: {source}")
        if not re.fullmatch(r"[a-z0-9-]+", s["agent"]) or not (AGENTS / (s["agent"] + ".md")).is_file():
            raise ValueError(f"Missing agent: {sid}")
        if not ID.fullmatch(s["action"]) or s["action"] in actions:
            raise ValueError(f"Invalid/duplicate action: {sid}")
        if s["mode"] not in {"deterministic", "local-ai"} or s["risk"] not in {"R0", "R1", "R2", "R3"}:
            raise ValueError(f"Invalid executor/risk: {sid}")
        if s["data"] not in {"PUBLIC", "INTERNAL", "CONFIDENTIAL", "SECRET"}:
            raise ValueError(f"Invalid data class: {sid}")
        if not s["native_capabilities"] or any(not ID.fullmatch(x) for x in s["native_capabilities"]):
            raise ValueError(f"Invalid native mapping: {sid}")
        if not all(isinstance(s[k], str) and s[k].strip() for k in ("name", "description", "domain", "review")):
            raise ValueError(f"Missing documentation: {sid}")
        adapter = s["adapter_contract"]
        if adapter["status"] != "adapter-required":
            raise ValueError(f"Unreviewed adapter status: {sid}")
        if s["mode"] == "deterministic":
            script = Path(adapter["script"])
            expected = Path(".claude") / "skills" / source / "scripts"
            if adapter["kind"] != "argv-template" or script.parent != expected or not (ROOT / script).is_file():
                raise ValueError(f"Missing/invalid deterministic builder: {sid}")
            args = adapter["args"]
            if not isinstance(args, list) or not all(isinstance(x, str) and x for x in args):
                raise ValueError(f"Invalid builder arguments: {sid}")
            if set(args) & {"--register", "--replace", "--final"}:
                raise ValueError(f"Draft builder includes prohibited argument: {sid}")
            if source in {"gst-billing", "company-documents", "presentations"} and "--sample" not in args:
                raise ValueError(f"Missing sample marker: {sid}")
        elif adapter["kind"] != "sop":
            raise ValueError(f"Expected SOP adapter: {sid}")
        ids.add(sid); sources.add(source); actions.add(s["action"])
    actual = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
    if sources != actual:
        raise ValueError(f"Catalog/source mismatch: {sources ^ actual}")
    raw = read_json(ROOT / "automations" / "workflows.json")
    if raw["schema_version"] != 1:
        raise ValueError("Unsupported workflow schema")
    workflow_ids = set()
    for w in raw["workflows"]:
        wid = w["id"]
        if not ID.fullmatch(wid) or wid in workflow_ids:
            raise ValueError(f"Invalid/duplicate workflow ID: {wid}")
        if w["enabled"] is not False or w["scope"] not in {"company", "project"} or w["timezone"] != "company-configured":
            raise ValueError(f"Workflow must be disabled and scoped: {wid}")
        if w["trigger"] not in {"daily","weekly","monthly","manual","on_stage_approval","on_change_request"}:
            raise ValueError(f"Unknown trigger: {wid}")
        if not isinstance(w["requires_registration"], bool):
            raise ValueError(f"Invalid registration scope: {wid}")
        if any(step["skill"] in {"scs-design.gst-billing", "scs-design.gst-filing"} for step in w["steps"]) and not w["requires_registration"]:
            raise ValueError(f"GST workflow must specify registration scope: {wid}")
        if not w["review"].strip() or not w["steps"]:
            raise ValueError(f"Missing review/steps: {wid}")
        for step in w["steps"]:
            if step["skill"] not in ids or not step["inputs"] or not step["outputs"]:
                raise ValueError(f"Invalid step: {wid}")
            for k in ("inputs", "outputs"):
                if len(set(step[k])) != len(step[k]) or not all(SCOPE.fullmatch(x) for x in step[k]):
                    raise ValueError(f"Invalid {k}: {wid}")
        workflow_ids.add(wid)
    return {"package": c["package_id"], "version": c["version"], "skills": len(ids),
            "workflows": len(workflow_ids), "valid": True}


def native_manifest(s, version, revision):
    """LucyOS v1 candidate manifest; never an authorization or installer."""
    ai = s["mode"] == "local-ai"
    return {
        "schema_version": 1, "skill_id": s["id"], "name": s["name"],
        "version": version, "description": s["description"],
        "capabilities": [s["id"] + "." + s["action"]],
        "executor_classes": ["A"] if ai else ["DET"],
        "platforms": ["any"],
        "requirements": {"network": False, "ai": ai, "offline_supported": True},
        "cost_class": "F0", "risk_class": s["risk"], "data_class": s["data"],
        "priority": "P1", "enabled": False, "lifecycle_state": "DISCOVERED",
        "feature_flag": s["id"], "actions": [s["action"]],
        "permissions": ["read_scoped_input", "write_private_draft"],
        "fallback": ["manual_owner_review"],
        "references": [f"{REPO}/blob/{revision}/.claude/skills/{s['source']}/SKILL.md",
                       f"{REPO}/blob/{revision}/docs/LUCYOS_INTEGRATION.md"],
        "implementation_notes": "Candidate only; reuse native LucyOS capabilities: " + ", ".join(s["native_capabilities"]) +
            ". No execution hook is registered. A scoped adapter and LearnRepo lifecycle review are required.",
        "approval_rule": {"draft_only": True, "review": s["review"],
                          "external_actions": "denied; use LucyOS owner approval in separate capability"},
        "evidence": {"required": ["source_revision", "input_artifact_refs", "draft_artifact_refs", "review_status"]},
        "idempotency": {"owner": "LucyOS", "scope": "company/project/registration/workflow/event_key"},
        "rollback": {"action": "disable candidate; discard unapproved draft; retain evidence in LucyOS"},
        "cost_notes": "Local candidate; existing document tool dependencies need isolated environment; no paid API."
    }


def export_lucyos(output, revision):
    validate()
    if not REVISION.fullmatch(revision):
        raise ValueError("Provide an exact 40-character Git commit SHA")
    output = Path(output)
    c = catalog()
    payloads = {s["id"] + ".manifest.json": json.dumps(native_manifest(s, c["version"], revision),
                 indent=2, sort_keys=True) + "\n" for s in c["skills"]}
    # Refuse to overwrite existing manifests, including symlinks; identical exports are harmless.
    if output.is_symlink():
        raise ValueError("Output directory must not be a symlink")
    for name, content in payloads.items():
        p = output / name
        if p.is_symlink() or (p.exists() and (not p.is_file() or p.read_text(encoding="utf-8") != content)):
            raise ValueError(f"Refusing to overwrite: {name}")
    output.mkdir(parents=True, exist_ok=True)
    created = 0
    for name, content in payloads.items():
        p = output / name
        if not p.exists():
            with p.open("x", encoding="utf-8") as f:
                f.write(content)
            created += 1
    return {"exported": len(payloads), "created": created, "enabled": 0,
            "lifecycle": "DISCOVERED", "source_revision": revision}


def plan(workflow_id, company_id, project_id, event_key, revision, registration_id=None):
    """Return a proposed, non-executable handoff; do not submit tasks or schedule."""
    validate()
    if not REVISION.fullmatch(revision):
        raise ValueError("Provide an exact 40-character Git commit SHA")
    if not SCOPE.fullmatch(company_id) or (project_id is not None and not SCOPE.fullmatch(project_id)):
        raise ValueError("Use opaque company/project IDs, not paths or client names")
    if not KEY.fullmatch(event_key):
        raise ValueError("Use an opaque event key or period, not private data")
    w = next((x for x in workflows() if x["id"] == workflow_id), None)
    if w is None:
        raise ValueError("Unknown workflow")
    if (w["scope"] == "project") != (project_id is not None):
        raise ValueError("Project workflows require a project ID; company workflows prohibit it")
    if (w["requires_registration"] is True) != (registration_id is not None):
        raise ValueError("Finance workflows require an opaque registration ID; other workflows prohibit it")
    if registration_id is not None and not SCOPE.fullmatch(registration_id):
        raise ValueError("Use an opaque registration ID, not a GSTIN or path")
    canonical = json.dumps([catalog()["package_id"], company_id, project_id, registration_id, workflow_id, event_key],
                           separators=(",", ":"))
    return {"schema_version": 1, "kind": "scs-design.workflow-proposal",
            "package_version": catalog()["version"], "source_revision": revision,
            "workflow_id": workflow_id, "company_id": company_id, "project_id": project_id,
            "registration_id": registration_id, "event_key": event_key, "idempotency_key": hashlib.sha256(canonical.encode()).hexdigest(),
            "mode": "draft-only", "enabled": False, "trigger": w["trigger"],
            "steps": w["steps"], "review": w["review"],
            "execution": "not scheduled or submitted; resolve private inputs and approvals in LucyOS"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate")
    sub.add_parser("list")
    export = sub.add_parser("export-lucyos")
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--source-ref", required=True)
    planner = sub.add_parser("plan")
    planner.add_argument("workflow")
    planner.add_argument("--company", required=True)
    planner.add_argument("--project")
    planner.add_argument("--registration")
    planner.add_argument("--event-key", required=True)
    planner.add_argument("--source-ref", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            result = validate()
        elif args.command == "list":
            validate()
            result = {"catalog": catalog(), "workflows": workflows()}
        elif args.command == "export-lucyos":
            result = export_lucyos(args.output, args.source_ref)
        else:
            result = plan(args.workflow, args.company, args.project, args.event_key, args.source_ref, args.registration)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
