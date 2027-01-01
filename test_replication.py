
import json
import urllib.request
import urllib.error
import hashlib
import hmac
from getpass import getpass

BASE = "http://localhost:8000"
KEY = "replication-check-20261229"

write_token = getpass("WRITE token: ").strip()
read_token = getpass("READ token: ").strip()
hmac_secret = getpass("HMAC secret: ").strip()

def call(method, path, token, body=None, signature=None):
    headers = {
        "Authorization": "Bearer " + token,
        "X-Tenant-ID": "demo",
        "X-Namespace": "production"
    }

    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body).encode()

    if signature:
        headers["X-Signature"] = signature

    req = urllib.request.Request(
        BASE + path, data=body, headers=headers, method=method
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        print("HTTP ERROR:", e.code, e.read().decode())
        return None

put_result = call(
    "PUT", f"/v1/cache/{KEY}", write_token,
    {"value": "replication verification", "ttl": 300}
)

print("\nPUT RESULT:")
print(json.dumps(put_result, indent=2))

message = "GET:/stats:demo:production"
signature = hmac.new(
    hmac_secret.encode(),
    message.encode(),
    hashlib.sha256
).hexdigest()

stats = call("GET", "/stats", read_token, signature=signature)

print("\nREPLICATION STATUS:")
if stats:
    print(json.dumps(stats.get("replication", {}), indent=2))
