import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from ont_privacy.client import Client, DeviceError
from ont_privacy.snapshot import assess, target_kind

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/post-reboot-config.json"


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.good = json.loads(EXAMPLE.read_text())

    def test_config_pass_does_not_claim_reboot_or_runtime(self):
        result = assess(self.good)
        self.assertTrue(result["configuration_pass"])
        self.assertFalse(result["runtime_proven"])
        self.assertFalse(result["reboot_persistence_proven"])

    def test_missing_services_are_unknown(self):
        del self.good["services"]
        result = assess(self.good)
        self.assertFalse(result["configuration_pass"])
        self.assertIsNone(result["checks"]["telnet_lan_disabled"])

    def test_external_backup_acs_fails(self):
        self.good["management"]["backup_acs_targets"][1] = "non-loopback"
        self.assertFalse(assess(self.good)["configuration_pass"])

    def test_missing_bucpe_target_fails(self):
        del self.good["bucpe"]["targets"]["reportpath2"]
        self.assertFalse(assess(self.good)["configuration_pass"])

    def test_missing_endpoint_is_unknown_not_empty(self):
        self.assertEqual(target_kind(None), "unknown")
        self.assertEqual(target_kind(""), "empty")

    def test_no_password_retry_on_login_rejection(self):
        client = Client()
        with patch.object(client, "json", side_effect=[{"challenge": "SYNTHETIC_CHALLENGE"}, {"errorCode": 1}]) as request:
            with self.assertRaises(DeviceError):
                client.login("user", "SYNTHETIC_INPUT")
            self.assertEqual(request.call_count, 2)

    def test_invalid_snapshot_schema_is_rejected(self):
        with self.assertRaises(ValueError):
            assess({"management": {}})


class ServiceSelectorTests(unittest.TestCase):
    def test_misleading_management_label_cannot_hide_mixed_service(self):
        from test_project import fixture
        from ont_privacy.planner import prepare, PlanError
        data = fixture().replace(b'Name="ucServiceList" Value="1"', b'Name="ucServiceList" Value="3"')
        with self.assertRaises(PlanError):
            prepare(data, "1_TR069_R_VID_EXAMPLE")
