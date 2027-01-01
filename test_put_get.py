import json
import urllib.request
import urllib.error
from getpass import getpass

BASE = "http://localhost:8000"
KEY = "same-process-check-20261229"

write_token = getpass("WRITE token: ").strip()
read_token = getpass("READ token: ").strip()

def call(method, token, body=None):
    headers = {
        "Authorization": "Bearer " + token,
        "X-Tenant-ID": "demo",
        "X-Namespace": "production"
    }

    data = json.dumps(body).encode() if body else None
    if data:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(
        f"{BASE}/v1/cache/{KEY}",
        data=data,
        headers=headers,
        method=method
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            result = r.read().decode()
            print(method, r.status, result)
            return json.loads(result)
    except urllib.error.HTTPError as e:
        print(method, e.code, e.read().decode())
        return None

call("PUT", write_token, {
    "value": "same process verification",
    "ttl": 300
})

call("GET", read_token)
