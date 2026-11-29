import argparse
import getpass
import hashlib
import json
from pathlib import Path
import sys

from .client import Client, DeviceError
from .files import write_private
from .snapshot import MANAGEMENT, SERVICES, ENV1, ENV2, DEFAULT_WAN, sanitized, assess


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only local ONT audit; never enables Telnet or changes device configuration")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("audit", "backup"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--host", default="192.168.1.1")
        cmd.add_argument("--username", default="user")
        cmd.add_argument("--output", required=True)
    sub.choices["audit"].add_argument("--management-object", default=DEFAULT_WAN)
    verify = sub.add_parser("verify")
    verify.add_argument("snapshot")
    args = parser.parse_args(argv)
    try:
        if args.command == "verify":
            result = assess(json.loads(Path(args.snapshot).read_text()))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["configuration_pass"] else 2
        client = Client(args.host)
        client.login(args.username, getpass.getpass("Local management password: "))
        if args.command == "backup":
            blob = client.request("/hgdumpcfg", limit=8 * 1024 * 1024)
            # HTML is not a valid configuration export even if the HTTP status was 200.
            if len(blob) < 1024 or blob.lstrip().startswith((b"<", b"<!")):
                raise DeviceError("Export is empty, too small or resembles an HTML login page")
            write_private(args.output, blob)
            print(json.dumps({"bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
                              "restore_tested": False}, indent=2))
            return 0
        paths = [MANAGEMENT, SERVICES, ENV1, ENV2, args.management_object]
        objects = client.objects(paths)
        try:
            bucpe = client.bucpe()
        except DeviceError:
            bucpe = None
        snapshot = sanitized(objects, bucpe, args.management_object)
        write_private(args.output, (json.dumps(snapshot, indent=2) + "\n").encode())
        print(json.dumps(assess(snapshot), indent=2))
        return 0
    except (DeviceError, OSError, ValueError) as exc:
        # Avoid displaying HTTP request URLs, cookies or device responses in errors.
        print("Operation stopped: " + (str(exc) if isinstance(exc, DeviceError) else "check local input/output files"), file=sys.stderr)
        return 1
