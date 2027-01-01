import urllib.request
import urllib.error
import hashlib
import hmac
import json
from getpass import getpass

BASE = "http://localhost:8000"

token = getpass("READ token: ").strip()
secret = getpass("HMAC secret: ").strip()

if not token or not secret:
    raise SystemExit("Token or HMAC secret is empty.")

message = "GET:/stats:demo:production"

signature = hmac.new(
    secret.encode("utf-8"),
    message.encode("utf-8"),
    hashlib.sha256
).hexdigest()

req = urllib.request.Request(
    BASE + "/stats",
    headers={
        "Authorization": "Bearer " + token,
        "X-Tenant-ID": "demo",
        "X-Namespace": "production",
        "X-Signature": signature
    }
)

try:
    with urllib.request.urlopen(req, timeout=30) as response:
        print("HTTP:", response.status)
        print(json.dumps(json.loads(response.read()), indent=2))
except urllib.error.HTTPError as e:
    print("HTTP:", e.code)
    print("DETAIL:", e.read().decode())
