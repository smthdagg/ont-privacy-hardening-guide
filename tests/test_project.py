import json
from pathlib import Path
import tempfile
import unittest
import urllib.request
import xml.etree.ElementTree as ET

from ont_privacy.client import Client, DeviceError, SameOriginRedirect
from ont_privacy.files import write_private
from ont_privacy.planner import prepare, PlanError
from ont_privacy.privacy import findings
from ont_privacy.snapshot import sanitized, assess, MANAGEMENT, SERVICES, ENV1, ENV2


def fixture():
    root = ET.Element("Config", Name="ROOT")
    rows = [
        ("WAN_CONNECTION_ATTR_TAB", {"aucWanName": "1_TR069_R_VID_EXAMPLE", "ucEnable": "1", "ucServiceList": "1"}),
        ("WAN_CONNECTION_ATTR_TAB", {"aucWanName": "2_INTERNET_B_VID_EXAMPLE", "ucEnable": "1", "aucPppoePassword": "<REDACTED>"}),
        ("PON_BINDING_CONFIG", {"registration": "<REDACTED>"}),
        ("REMOTEMGT_TR069_ATTR_TAB", {"ucPeriodicInformEnable": "1", "ucStunEnable": "1", "aucAcsUrl": "http://acs.example.invalid/", "aucAcsUrl1": "", "aucAcsUrl2": ""}),
        ("APP_SERVICE_MANAGE_ATTR_TAB", {k: "1" for k in ("ucTelnetEnable", "ucTelnetWANEnable", "ucSshEnable", "ucFtpEnable")}),
        ("SWM_GLOBLE_ATTR_CFG_TAB", {"aucJSONAddr": "plugins.example.invalid"}),
        ("SWM_EXECENV_ATTR_CFG_TAB", {"aucName": "JVM", "ucEnable": "1"}),
        ("SWM_EXECENV_ATTR_CFG_TAB", {"aucName": "OSGi", "ucEnable": "1"}),
    ]
    for name, values in rows:
        d = ET.SubElement(root, "Dir", Name=name)
        for key, value in values.items():
            ET.SubElement(d, "Value", Name=key, Value=value)
    return ET.tostring(root)


class ProjectTests(unittest.TestCase):
    def test_refuses_public_targets(self):
        with self.assertRaises(DeviceError):
            Client("example.invalid")
        with self.assertRaises(DeviceError):
            Client("127.0.0.1")

    def test_redirect_does_not_send_session_to_another_origin(self):
        handler = SameOriginRedirect(("http", "192.168.1.1"))
        with self.assertRaises(DeviceError):
            handler.redirect_request(urllib.request.Request("http://192.168.1.1/"), None, 302, "", {}, "http://example.invalid/")

    def test_snapshot_excludes_identity_and_credentials(self):
        mg = {"fullPath": MANAGEMENT, "URL": "http://acs.example.invalid/", "Password": "SYNTHETIC_SECRET", "Username": "SYNTHETIC_USER", "UUID": "SYNTHETIC_ID"}
        result = json.dumps(sanitized([mg], {"UUID": "SYNTHETIC_ID", "deviceinfo": {"SerialNum": "SYNTHETIC_SN"}}))
        for value in ("SYNTHETIC_SECRET", "SYNTHETIC_USER", "SYNTHETIC_ID", "SYNTHETIC_SN", "acs.example.invalid"):
            self.assertNotIn(value, result)

    def test_missing_fields_are_not_a_pass(self):
        result = assess(sanitized([], None))
        self.assertFalse(result["configuration_pass"])
        self.assertIsNone(result["checks"]["periodic_inform"])
        self.assertFalse(result["reboot_persistence_proven"])

    def test_plan_preserves_internet_and_pon(self):
        before = ET.fromstring(fixture())
        data, changes = prepare(fixture(), "1_TR069_R_VID_EXAMPLE")
        after = ET.fromstring(data)
        for index in (1, 2):
            self.assertEqual(ET.tostring(before.findall("Dir")[index]), ET.tostring(after.findall("Dir")[index]))
        self.assertTrue(changes)
        self.assertNotIn("acs.example.invalid", json.dumps(changes))

    def test_rejects_ambiguous_and_mixed_connections(self):
        for name in ("2_INTERNET_B_VID_EXAMPLE", "TR069_INTERNET", "UNKNOWN_TR069"):
            with self.assertRaises(PlanError):
                prepare(fixture(), name)

    def test_plan_is_idempotent(self):
        once, _ = prepare(fixture(), "1_TR069_R_VID_EXAMPLE")
        twice, changes = prepare(once, "1_TR069_R_VID_EXAMPLE")
        self.assertEqual(once, twice)
        self.assertEqual(changes, [])

    def test_refuses_to_overwrite_private_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backup"
            write_private(path, b"first")
            with self.assertRaises(FileExistsError):
                write_private(path, b"second")
            self.assertEqual(path.read_bytes(), b"first")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_privacy_scan_finds_identity(self):
        mac = ":".join(["ab", "cd", "ef", "01", "23", "45"])
        self.assertIn("MAC-like identifier", findings("example.txt", mac))
        secret = '"' + "AdminPassword" + '": "' + "private-credential" + '"'
        self.assertIn("possible hardcoded credential", findings("example.txt", secret))
        self.assertFalse(findings("example.txt", '"' + "AdminPassword" + '": "<REDACTED>"'))


if __name__ == "__main__":
    unittest.main()
