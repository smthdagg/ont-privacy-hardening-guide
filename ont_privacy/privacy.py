"""Conservative publication checks; never a guarantee of anonymization."""
import re
from pathlib import Path

BINARY_SUFFIXES = (".dat", ".bin", ".cookies", ".pcap", ".pcapng", ".jar", ".tar", ".tar.gz", ".log")
ALLOWED_IPS = {"127.0.0.1", "192.168.1.1", "192.168.1.2", "192.168.0.0", "10.0.0.0", "172.16.0.0", "0.0.0.0"}
MAC = re.compile(r"(?i)(?<![0-9a-f])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f])")
UUID = re.compile(r"(?i)\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b")
IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
HOME = re.compile(r"/(?:Users|home)/[A-Za-z0-9_.-]+/")
SERIAL = re.compile(r"\bSCTY[A-Z0-9]{6,}\b")
SECRET = re.compile(r'''(?ix)["']?(?:AdminPassword|TelnetPassword|UserPassword|FtpPassword|SSHPassword|ConnectionRequestPassword|token)["']?\s*[:=]\s*["']([^"'\n]+)["']''')


def findings(path, text):
    issues = []
    if str(path).lower().endswith(BINARY_SUFFIXES):
        issues.append("private/binary artifact extension")
    for label, regex in (("MAC-like identifier", MAC), ("UUID", UUID), ("personal absolute path", HOME), ("device serial", SERIAL)):
        if regex.search(text):
            issues.append(label)
    if any(m.group() not in ALLOWED_IPS for m in IP.finditer(text)):
        issues.append("non-example IPv4 address")
    for match in SECRET.finditer(text):
        value = match.group(1)
        if not any(k in value.upper() for k in ("REDACTED", "EXAMPLE", "SYNTHETIC", "NOT RETURNED", "PLACEHOLDER")):
            issues.append("possible hardcoded credential")
    return issues
