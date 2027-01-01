import os
import urllib.request
import urllib.parse

# Read .env without requiring python-dotenv
with open(".env", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(
                k.strip(),
                v.strip().strip('"').strip("'")
            )

key = "demo:production:replication-check-20261229"
urls = os.getenv("FLASHCACHE_NODE_URLS", "").split(",")

for raw in urls:
    node = raw.strip().rstrip("/")
    if not node:
        continue

    url = f"{node}/cache/{urllib.parse.quote(key, safe='')}"
    print("\nNODE:", node)

    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            print("HTTP:", r.status)
            print("BODY:", r.read().decode())
    except Exception as e:
        print("ERROR:", repr(e))