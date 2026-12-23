#!/usr/bin/env python3
"""Add one push to the monthly session log. GitHub runs this after every push; no AI is involved.

    python tools/session_log.py EVENT.json LOG_FOLDER

Only names already public in the repo are written: time, branch, commit titles and file names.
"""
import json
import re
import subprocess
import sys
from pathlib import Path


def plain(text, limit=100):
    """One line of plain text, with nothing that could act as a link, mention or formatting."""
    return re.sub(r"[^\w .,:;()/#+-]", "", " ".join(str(text).split()))[:limit]


def changed(commits):
    """File names from git, because GitHub leaves them out of the event it gives to workflows."""
    done = subprocess.run(["git", "show", "--name-only", "--format=", *(c["id"] for c in commits)],
                          capture_output=True, text=True, check=True)
    return sorted(set(done.stdout.split("\n")) - {""})


def entry(event, files):
    commits = event.get("commits") or []
    if not commits:
        return ""
    branch = event["ref"].removeprefix("refs/heads/")
    when = commits[-1]["timestamp"][:16].replace("T", " ")
    lines = [f"## {when} {plain(branch)}"]
    lines += [f"- {c['id'][:7]} {plain(c['message'].splitlines()[0] if c['message'] else '')}" for c in commits[-10:]]
    lines.append(f"- Files ({len(files)}): " + ", ".join(plain(f) for f in files[:12]) + (" ..." if len(files) > 12 else ""))
    return "\n".join(lines) + "\n\n"


def main():
    event = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    commits = event.get("commits") or []
    text = entry(event, changed(commits)) if commits else ""
    if text:
        month = text[3:10]
        path = Path(sys.argv[2]) / f"{month}.md"
        old = path.read_text(encoding="utf-8") if path.exists() else f"# Session log {month}\n\n"
        path.write_text(old + text, encoding="utf-8")


if __name__ == "__main__":
    main()
