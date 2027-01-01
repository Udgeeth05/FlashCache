from getpass import getpass
import urllib.request
import urllib.error
import json

token = getpass("Paste WRITE token: ").strip()

if not token:
    print("ERROR: Token is empty.")
    raise SystemExit(1)

print("Token loaded:", bool(token))

req = urllib.request.Request(
    "http://localhost:8000/v1/cache/auth-final-test",
    data=json.dumps({
        "value": "Authentication verified",
        "ttl": 300
    }).encode(),
    headers={
        "Authorization": "Bearer " + token,
        "X-Tenant-ID": "demo",
        "X-Namespace": "production",
        "Content-Type": "application/json"
    },
    method="PUT"
)

try:
    with urllib.request.urlopen(req, timeout=20) as r:
        print("HTTP:", r.status)
        print(r.read().decode())
except urllib.error.HTTPError as e:
    print("HTTP:", e.code)
    print("DETAIL:", e.read().decode())
