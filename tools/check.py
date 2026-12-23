#!/usr/bin/env python3
"""Look for private data and secrets before they reach GitHub.

    python tools/check.py            every file in git
    python tools/check.py --staged   only what is about to be committed (the git hook runs this)

Names that must never appear, such as clients, go one per line in company/private-words.txt, which git ignores.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORDS = ROOT / "company" / "private-words.txt"
EXAMPLES = {"27AAPFU0939F1ZV", "AAPFU0939F"}  # widely published format example
CLIENT_FILES = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".dwg", ".skp", ".zip", ".jpg", ".jpeg", ".png",
                ".heic", ".pem", ".key", ".p12", ".pfx", ".env"}
PATTERNS = {
    "GSTIN": r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b",
    "PAN": r"\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b",
    "Aadhaar number": r"(?<![\d.,-])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\d.,-])",
    "bank IFSC": r"\b[A-Z]{4}0[A-Z0-9]{6}\b",
    "phone number": r"\+91[ -]?[6-9]\d{4}[ -]?\d{5}\b",
    "email address": r"\b[\w.+-]+@(?!example\.|users\.noreply\.|anthropic\.com)[\w-]+\.[a-z]{2,}\b",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "access key": r"\b(?:gh[pousr]_\w{30,}|github_pat_\w{30,}|sk-[\w-]{20,}|AKIA[A-Z0-9]{16}|AIza[\w-]{35}|xox[abp]-[\w-]{10,})",
    "password": r"(?i)\b(?:password|passwd|secret|api_key|token)\b[\"']?\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']",
}

# Git commits and file fingerprints. By chance, about 1 commit in 75 holds 12 digits that look like an Aadhaar number.
FINGERPRINT = re.compile(r"\b(?=[0-9a-f]*[a-f])(?:[0-9a-f]{40}|[0-9a-f]{64})\b")


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def private_words():
    if not WORDS.exists():
        return []
    return [w.strip() for w in WORDS.read_text(encoding="utf-8").splitlines() if len(w.strip()) > 2]


def scan(name, text, words=()):
    """Findings as "file:line: what". The value itself is never printed, so logs stay clean."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for what, pattern in PATTERNS.items():
            part = FINGERPRINT.sub(" ", line) if what == "Aadhaar number" else line
            if any(m.group(0) not in EXAMPLES for m in re.finditer(pattern, part)):
                found.append(f"{name}:{number}: {what}")
        if any(w.lower() in line.lower() for w in words):
            found.append(f"{name}:{number}: a name from private-words.txt")
    return found


def main():
    staged = "--staged" in sys.argv[1:]
    listing = ("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z") if staged else ("ls-files", "-z")
    found, words = [], private_words()
    for name in filter(None, git(*listing).decode().split("\0")):
        if Path(name).suffix.lower() in CLIENT_FILES or Path(name).name.startswith(".env"):
            found.append(f"{name}: this kind of file stays out of git")
            continue
        data = git("show", f":{name}")
        if b"\0" not in data:
            found += scan(name, data.decode("utf-8", "replace"), words)
    if found:
        sys.exit("STOP: private data or secrets found. Remove them before committing:\n" + "\n".join(found))
    print("No private data found")


if __name__ == "__main__":
    main()
