"""Prepare narrowly scoped candidate XML offline; never deploy it."""
import xml.etree.ElementTree as ET


class PlanError(ValueError):
    pass


def prepare(data, management_wan):
    if b"<!DOCTYPE" in data.upper():
        raise PlanError("DOCTYPE is not supported")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise PlanError("Invalid XML") from exc
    if root.tag != "Config" or root.get("Name") != "ROOT":
        raise PlanError("Unsupported configuration format")
    name = management_wan.upper()
    if "TR069" not in name or any(k in name for k in ("INTERNET", "IPTV", "VOIP")):
        raise PlanError("Select a dedicated TR069 connection, never a mixed service")
    dirs = root.findall("Dir")
    wan_dirs = [d for d in dirs if d.get("Name") == "WAN_CONNECTION_ATTR_TAB"
                and any(v.get("Name") == "aucWanName" and v.get("Value") == management_wan for v in d.findall("Value"))]
    if len(wan_dirs) != 1:
        raise PlanError("Expected exactly one matching management connection")
    wan_fields = {v.get("Name"): v.get("Value") for v in wan_dirs[0].findall("Value")}
    # On the verified firmware, selector 1 is the dedicated TR069 service.
    # Do not trust a user-editable connection label to prove isolation.
    if wan_fields.get("ucServiceList") != "1":
        raise PlanError("Unsupported or mixed service selector; confirm the dedicated management service")
    changes = []

    def patch(directory, values, required=True):
        fields = {v.get("Name"): v for v in directory.findall("Value")}
        if required and not set(values).issubset(fields):
            raise PlanError("Missing expected fields in " + directory.get("Name", "unknown"))
        for key, new in values.items():
            node = fields.get(key)
            if node is None:
                continue
            old = node.get("Value", "")
            if old != new:
                # The plan intentionally omits original endpoint/credential values.
                changes.append({"table": directory.get("Name"), "field": key, "new": new})
                node.set("Value", new)

    patch(wan_dirs[0], {"ucEnable": "0"})
    groups = {key: [d for d in dirs if d.get("Name") == key] for key in (
        "REMOTEMGT_TR069_ATTR_TAB", "APP_SERVICE_MANAGE_ATTR_TAB", "SWM_GLOBLE_ATTR_CFG_TAB", "SWM_EXECENV_ATTR_CFG_TAB")}
    for key in ("REMOTEMGT_TR069_ATTR_TAB", "APP_SERVICE_MANAGE_ATTR_TAB", "SWM_GLOBLE_ATTR_CFG_TAB"):
        if len(groups[key]) != 1:
            raise PlanError("Expected a single supported table: " + key)
    patch(groups["REMOTEMGT_TR069_ATTR_TAB"][0], {
        "ucPeriodicInformEnable": "0", "ucStunEnable": "0", "aucAcsUrl": "http://127.0.0.1:9/disabled",
        "aucAcsUrl1": "", "aucAcsUrl2": ""})
    patch(groups["APP_SERVICE_MANAGE_ATTR_TAB"][0], {
        "ucTelnetEnable": "0", "ucTelnetWANEnable": "0", "ucSshEnable": "0", "ucFtpEnable": "0"})
    patch(groups["SWM_GLOBLE_ATTR_CFG_TAB"][0], {"aucJSONAddr": "127.0.0.1"})
    found = set()
    for directory in groups["SWM_EXECENV_ATTR_CFG_TAB"]:
        fields = {v.get("Name"): v.get("Value") for v in directory.findall("Value")}
        env = fields.get("aucName")
        if env in ("JVM", "OSGi"):
            if env in found:
                raise PlanError("Duplicate execution environment")
            found.add(env)
            patch(directory, {"ucEnable": "0"})
    if found != {"JVM", "OSGi"}:
        raise PlanError("Expected both JVM and OSGi environments")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), changes
