"""Small same-origin HTTP client for the tested firmware's local API."""
import hashlib
import http.cookiejar
import ipaddress
import json
import urllib.error
import urllib.parse
import urllib.request


class DeviceError(RuntimeError):
    pass


class SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, origin):
        self.origin = origin

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlsplit(newurl)
        if (parsed.scheme, parsed.netloc) != self.origin:
            raise DeviceError("Refused a redirect outside the management origin")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    def __init__(self, host="192.168.1.1", timeout=8):
        try:
            address = ipaddress.IPv4Address(host)
        except ipaddress.AddressValueError as exc:
            raise DeviceError("Use a numeric private IPv4 management address") from exc
        networks = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
        if not any(address in n for n in networks):
            raise DeviceError("Only RFC1918 management addresses are supported")
        self.base = "http://" + str(address)
        self.timeout = timeout
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            SameOriginRedirect(("http", str(address))),
        )

    def request(self, path, payload=None, limit=2 * 1024 * 1024):
        if not path.startswith("/") or path.startswith("//"):
            raise DeviceError("Expected an origin-relative path")
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data=data)
        if data is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded; charset=UTF-8")
        try:
            with self.opener.open(req, timeout=self.timeout) as response:
                body = bytearray()
                while True:
                    chunk = response.read1(min(65536, limit + 1 - len(body)))
                    if not chunk:
                        break
                    body.extend(chunk)
                    if len(body) > limit:
                        raise DeviceError("Response exceeded size limit")
                expected = response.headers.get("Content-Length")
                if expected and int(expected) != len(body):
                    raise DeviceError("Incomplete response; do not use it as a backup")
                return bytes(body)
        except urllib.error.HTTPError as exc:
            raise DeviceError("Management API returned HTTP " + str(exc.code)) from None
        except (OSError, ValueError) as exc:
            raise DeviceError("Local management request failed") from exc

    def json(self, path, payload=None):
        try:
            return json.loads(self.request(path, payload))
        except (ValueError, UnicodeError) as exc:
            raise DeviceError("Device returned invalid JSON") from exc

    def login(self, username, password):
        challenge = self.json("/getChallengeStr")
        if "challenge" not in challenge:
            if challenge.get("errorCode") == 0:
                status = self.json("/getLogStatus")
                if status.get("login"):
                    return status
            raise DeviceError("Session unavailable; release an existing session before retrying")
        digest = hashlib.md5((challenge["challenge"] + ":" + password).encode()).hexdigest()
        # This implements the observed device protocol, not a password-storage scheme.
        query = urllib.parse.urlencode({"userName": username, "responseChallenge": digest})
        result = self.json("/lgDevice?" + query)
        if result.get("errorCode") != 0:
            raise DeviceError("Login rejected; stop rather than trying password lists")
        return self.json("/getLogStatus")

    def objects(self, paths):
        result = self.json("/getObjs?waitTimeoutMs=5000", [{"fullPath": p} for p in paths])
        if not isinstance(result, list) or not all(isinstance(x, dict) for x in result):
            raise DeviceError("Unexpected object response")
        return result

    def bucpe(self):
        query = urllib.parse.urlencode({"path": "hbus://miscd/getBucpe", "msgType": 237, "userTagData": 1})
        return self.json("/getHbusData?" + query)
