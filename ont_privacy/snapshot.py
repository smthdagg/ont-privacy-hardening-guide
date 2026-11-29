"""Allowlist-based snapshots: never return raw configuration or credentials."""
import ipaddress
import urllib.parse

MANAGEMENT = "InternetGatewayDevice.ManagementServer."
SERVICES = "InternetGatewayDevice.DeviceInfo.X_CMCC_ServiceManage."
ENV1 = "InternetGatewayDevice.SoftwareModules.ExecEnv.1."
ENV2 = "InternetGatewayDevice.SoftwareModules.ExecEnv.2."
DEFAULT_WAN = "InternetGatewayDevice.WANDevice.1.WANConnectionDevice.1.WANIPConnection.1."


def flag(value):
    if value in ("1", 1, True):
        return True
    if value in ("0", 0, False):
        return False
    return None


def target_kind(value):
    if value is None:
        return "unknown"
    if not value:
        return "empty"
    parsed = urllib.parse.urlsplit(value if "://" in value else "http://" + value)
    host = parsed.hostname
    if host == "localhost":
        return "loopback"
    try:
        return "loopback" if ipaddress.ip_address(host).is_loopback else "non-loopback"
    except (ValueError, TypeError):
        return "non-loopback" if host else "unknown"


def sanitized(objects, bucpe=None, wan_path=DEFAULT_WAN):
    by_path = {x.get("fullPath"): x for x in objects}
    mg = by_path.get(MANAGEMENT, {})
    services = by_path.get(SERVICES, {})
    wan = by_path.get(wan_path, {})
    snapshot = {
        "schema_version": 1,
        "management": {
            "periodic_inform": flag(mg.get("PeriodicInformEnable")),
            "stun": flag(mg.get("STUNEnable")),
            "acs_target": target_kind(mg.get("URL")),
            "backup_acs_targets": [target_kind(mg.get(k)) for k in ("URL1", "URL2")],
            "wan_enabled": flag(wan.get("Enable")),
            "wan_disconnected": wan.get("ConnectionStatus") == "Disconnected" if "ConnectionStatus" in wan else None,
        },
        "services": {k: flag(services.get(v)) for k, v in {
            "telnet_lan": "TelnetEnable", "telnet_wan": "TelnetWANEnable",
            "ssh": "SSHEnable", "ftp": "FtpEnable"}.items()},
        "environments": {
            "jvm_enabled": flag(by_path.get(ENV1, {}).get("Enable")),
            "osgi_enabled": flag(by_path.get(ENV2, {}).get("Enable")),
        },
        "bucpe": {"available": isinstance(bucpe, dict)},
    }
    if isinstance(bucpe, dict):
        keys = ("platdomain1", "platdomain2", "reportpath1", "reportpath2", "speedserver1", "speedserver2", "tracerouteserver", "plattimeserver")
        snapshot["bucpe"]["targets"] = {k: target_kind(bucpe.get(k)) for k in keys}
    return snapshot


def assess(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
        raise ValueError("Unsupported snapshot schema")
    for section in ("management", "services", "environments", "bucpe"):
        if not isinstance(snapshot.get(section, {}), dict):
            raise ValueError("Invalid snapshot section")
    checks = {}
    mg = snapshot.get("management", {})
    for k in ("periodic_inform", "stun", "wan_enabled"):
        value = mg.get(k)
        checks[k] = value is False if value is not None else None
    checks["acs_loopback"] = mg.get("acs_target") == "loopback" if mg.get("acs_target") else None
    backups = mg.get("backup_acs_targets")
    checks["backup_acs_local"] = (
        all(v in ("loopback", "empty") for v in backups)
        if isinstance(backups, list) and len(backups) == 2 else None
    )
    checks["management_wan_disconnected"] = mg.get("wan_disconnected")
    required = {
        "services": ("telnet_lan", "telnet_wan", "ssh", "ftp"),
        "environments": ("jvm_enabled", "osgi_enabled"),
    }
    for section, keys in required.items():
        for key in keys:
            value = snapshot.get(section, {}).get(key)
            checks[key + "_disabled"] = value is False if value is not None else None
    bucpe = snapshot.get("bucpe", {})
    targets = bucpe.get("targets", {})
    if not isinstance(targets, dict):
        raise ValueError("Invalid BUCPE targets")
    keys = ("platdomain1", "platdomain2", "reportpath1", "reportpath2", "speedserver1", "speedserver2", "tracerouteserver", "plattimeserver")
    checks["bucpe_targets_local"] = all(targets.get(k) in ("loopback", "empty") for k in keys) if bucpe.get("available") and targets else None
    return {"checks": checks, "configuration_pass": bool(checks) and all(v is True for v in checks.values()),
            "runtime_proven": False, "reboot_persistence_proven": False}
