#!/usr/bin/env python3
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ont_privacy.files import write_private
from ont_privacy.planner import prepare, PlanError


def main():
    parser = argparse.ArgumentParser(description="Prepare a candidate locally; never deploy or reboot")
    parser.add_argument("input")
    parser.add_argument("--management-wan", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        candidate, changes = prepare(Path(args.input).read_bytes(), args.management_wan)
        write_private(args.output, candidate)
        write_private(args.output + "_md5", hashlib.md5(candidate).hexdigest().encode())
        write_private(args.output + ".plan.json", (json.dumps(changes, indent=2) + "\n").encode())
        print("Local candidate, checksum and redacted field plan created. No device changes made.")
        return 0
    except (OSError, PlanError):
        print("Stopped: unsupported input, ambiguous management connection or existing output", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
