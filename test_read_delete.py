import json
import urllib.request
import urllib.error
from getpass import getpass

BASE = "http://localhost:8000"
KEY = "auth-final-test"

def request(method, token, body=None):
    headers = {
        "Authorization": "Bearer " + token,
        "X-Tenant-ID": "demo",
        "X-Namespace": "production"
    }

    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body).encode()

    req = urllib.request.Request(
        f"{BASE}/v1/cache/{KEY}",
        data=body,
        headers=headers,
        method=method
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            result = r.read().decode()
            print(f"\n{method} HTTP:", r.status)
            print(result)
            return r.status
    except urllib.error.HTTPError as e:
        print(f"\n{method} HTTP:", e.code)
        print(e.read().decode())
        return e.code

read_token = getpass("READ token: ").strip()
if not read_token:
    raise SystemExit("READ token is empty.")

request("GET", read_token)

write_token = getpass("WRITE token: ").strip()
if not write_token:
    raise SystemExit("WRITE token is empty.")

request("DELETE", write_token)
