#!/usr/bin/env python3
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ont_privacy.privacy import findings


def main():
    try:
        result = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT, check=True, capture_output=True)
        paths = [ROOT / name for name in result.stdout.decode().split("\0") if name]
    except (OSError, subprocess.CalledProcessError):
        paths = [p for p in ROOT.rglob("*") if p.is_file() and not any(part in (".git", "__pycache__", ".venv", "local", "private", "backups") for part in p.relative_to(ROOT).parts)]
    bad = []
    for path in paths:
        try:
            text = path.read_text()
        except (UnicodeError, OSError):
            bad.append((path.relative_to(ROOT), ["non-text or unreadable tracked file"]))
            continue
        problems = findings(path, text)
        if problems:
            bad.append((path.relative_to(ROOT), problems))
    for path, problems in bad:
        print(str(path) + ": " + ", ".join(problems))
    print("Privacy scan: " + ("FAILED" if bad else "passed") + "; manual review is still required")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
