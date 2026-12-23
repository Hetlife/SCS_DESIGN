#!/usr/bin/env python3
"""Print a short summary for the start of a session: who works on what, the notes, and recent changes."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def git(*args, timeout=15):
    try:
        done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return ""
    return done.stdout.strip()


def section(text, name):
    lines, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower() == name
        elif inside and line.strip():
            lines.append(line)
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--agent", help="Show compact local coordinator status")
    ap.add_argument("--local-only", action="store_true", help="Do not fetch remote refs")
    args = ap.parse_args()
    if not args.local_only:
        git("fetch", "--quiet", "--prune", "origin")
    if args.agent:
        report = subprocess.run([sys.executable,"-m","scs_design.coord","--actor",args.agent,"status"],
                                cwd=ROOT, capture_output=True, text=True, timeout=12)
        if report.returncode == 0:
            print("LOCAL COORDINATION", report.stdout.strip())
        else:
            print("LOCAL COORDINATION unavailable; use PRs/notes")
    print(f"You are on: {git('branch', '--show-current') or 'no branch'}")
    print("\nOTHER WORK (these files are taken)")
    names = git("for-each-ref", "--format=%(refname:short)", "--no-merged=origin/main", "--sort=-committerdate",
                "refs/remotes/origin").split()
    names = [n for n in names if n not in ("origin", "origin/HEAD", "origin/session-log")]
    for name in names[:8]:
        files = git("diff", "--name-only", f"origin/main...{name}").splitlines()
        print(f"- {name[7:]} ({git('log', '-1', '--format=%cr', name)}): {', '.join(files[:6])}"
              + (f" and {len(files) - 6} more" if len(files) > 6 else ""))
    if not names:
        print("- none")
    for path in sorted((ROOT / "notes").glob("*.md")):
        if path.name == "README.md":
            continue
        text = path.read_text(encoding="utf-8")
        lines = section(text, "now") + section(text, "next")
        if lines:
            print(f"\n{path.stem.upper()} NOTES")
            print("\n".join(lines[:10]))
    print("\nLAST CHANGES ON MAIN")
    print(git("log", "origin/main", "--no-merges", "-5", "--format=- %cs %s"))


if __name__ == "__main__":
    main()
