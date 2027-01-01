import json
import urllib.request
import urllib.error
from getpass import getpass

BASE = "http://localhost:8000"
KEY = "replication-check-20261229"

token = getpass("READ token: ").strip()

req = urllib.request.Request(
    f"{BASE}/v1/cache/{KEY}",
    headers={
        "Authorization": "Bearer " + token,
        "X-Tenant-ID": "demo",
        "X-Namespace": "production"
    }
)

try:
    with urllib.request.urlopen(req, timeout=20) as r:
        result = json.loads(r.read())
        print("HTTP:", r.status)
        print(json.dumps(result, indent=2))
        print("\nGET VERIFICATION:",
              "PASSED" if result.get("value") == "replication verification" else "FAILED")
except urllib.error.HTTPError as e:
    print("HTTP:", e.code)
    print(e.read().decode())
