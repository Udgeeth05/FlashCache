
import json
import os
import tempfile
import threading
import time

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from cache.engine import CacheEngine


NODE_ID = os.getenv("NODE_ID", "node-1")
CACHE_CAPACITY = int(os.getenv("CACHE_CAPACITY", "1000"))
STATE_FILE = os.getenv(
    "NODE_STATE_FILE",
    os.path.join("node-data", "state.json")
)

app = FastAPI(title="FlashCache Node", version="1.2.0")
cache = CacheEngine(capacity=CACHE_CAPACITY, policy="LRU")

state_lock = threading.RLock()
versions = {}


def load_state():
    global versions

    directory = os.path.dirname(STATE_FILE)
    if directory:
        os.makedirs(directory, exist_ok=True)

    if not os.path.exists(STATE_FILE):
        versions = {}
        return

    with open(STATE_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise RuntimeError("Invalid node state file")

    versions = data.get("versions", {})

    if not isinstance(versions, dict):
        raise RuntimeError("Invalid versions metadata")


def save_state():
    directory = os.path.dirname(STATE_FILE) or "."
    os.makedirs(directory, exist_ok=True)

    fd, temporary_path = tempfile.mkstemp(
        prefix="flashcache-state-",
        suffix=".tmp",
        dir=directory
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(
                {"versions": versions},
                file,
                separators=(",", ":")
            )
            file.flush()
            os.fsync(file.fileno())

        os.replace(temporary_path, STATE_FILE)

    finally:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)


load_state()


class CacheValue(BaseModel):
    value: object
    ttl: int = 300
    version: int = Field(default=0, ge=0)


class DeleteValue(BaseModel):
    version: int = Field(default=0, ge=0)


@app.get("/health")
def health():
    return {"status": "healthy", "node": NODE_ID}


@app.get("/node")
def node_info():
    return {
        "node": NODE_ID,
        "cache_size": cache.size(),
        "memory_bytes": cache.memory_bytes()
    }


@app.get("/internal/version/{key}")
def internal_version(key: str):
    with state_lock:
        record = versions.get(key)

        if record is None:
            return {
                "key": key,
                "version": -1,
                "deleted": False
            }

        return {
            "key": key,
            "version": int(record["version"]),
            "deleted": bool(record.get("deleted", False))
        }


@app.get("/internal/entries")
def internal_entries():
    entries = []
    now = time.time()

    with state_lock:
        store = getattr(cache.cache, "store", {})

        for key, item in list(store.items()):
            if not isinstance(item, dict):
                continue

            remaining_ttl = item.get("expire_at", 0) - now

            if remaining_ttl <= 0:
                cache.delete(key)
                continue

            record = versions.get(key, {
                "version": 0,
                "deleted": False
            })

            if record.get("deleted", False):
                continue

            entries.append({
                "key": key,
                "value": item.get("value"),
                "ttl": max(1, int(remaining_ttl)),
                "version": int(record["version"])
            })

        return {
            "node": NODE_ID,
            "entries": entries,
            "versions": {
                key: {
                    "version": int(record["version"]),
                    "deleted": bool(record.get("deleted", False))
                }
                for key, record in versions.items()
            }
        }


@app.get("/cache/{key}")
def get_cache(key: str):
    with state_lock:
        record = versions.get(key)

        if record and record.get("deleted", False):
            raise HTTPException(
                status_code=404,
                detail="Key deleted"
            )

        value = cache.get(key)

        if value is None:
            raise HTTPException(
                status_code=404,
                detail="Cache miss"
            )

        return {
            "node": NODE_ID,
            "key": key,
            "value": value,
            "version": int(record["version"]) if record else 0
        }


@app.put("/cache/{key}")
def put_cache(key: str, payload: CacheValue):
    if payload.ttl <= 0:
        raise HTTPException(
            status_code=400,
            detail="TTL must be positive"
        )

    with state_lock:
        current = versions.get(key, {
            "version": -1,
            "deleted": False
        })

        current_version = int(current["version"])

        if payload.version < current_version:
            return {
                "status": "stale_rejected",
                "node": NODE_ID,
                "key": key,
                "version": current_version
            }

        if (
            payload.version == current_version
            and current.get("deleted", False)
        ):
            return {
                "status": "stale_rejected",
                "node": NODE_ID,
                "key": key,
                "version": current_version
            }

        existing = cache.get(key)

        if (
            payload.version == current_version
            and existing is not None
        ):
            return {
                "status": "unchanged",
                "node": NODE_ID,
                "key": key,
                "version": current_version
            }

        previous = versions.get(key)

        versions[key] = {
            "version": payload.version,
            "deleted": False
        }

        try:
            save_state()
            cache.put(key, payload.value, payload.ttl)
        except Exception:
            if previous is None:
                versions.pop(key, None)
            else:
                versions[key] = previous
            save_state()
            raise

    return {
        "status": "stored",
        "node": NODE_ID,
        "key": key,
        "ttl": payload.ttl,
        "version": payload.version
    }


@app.delete("/cache/{key}")
def delete_cache(key: str, payload: DeleteValue | None = None):
    delete_version = payload.version if payload else 0

    with state_lock:
        current = versions.get(key, {
            "version": -1,
            "deleted": False
        })

        current_version = int(current["version"])

        if delete_version < current_version:
            return {
                "status": "stale_rejected",
                "node": NODE_ID,
                "key": key,
                "version": current_version
            }

        if (
            delete_version == current_version
            and current.get("deleted", False)
        ):
            return {
                "status": "unchanged",
                "node": NODE_ID,
                "key": key,
                "version": current_version
            }

        previous = versions.get(key)

        versions[key] = {
            "version": delete_version,
            "deleted": True
        }

        try:
            save_state()
            cache.delete(key)
        except Exception:
            if previous is None:
                versions.pop(key, None)
            else:
                versions[key] = previous
            save_state()
            raise

    return {
        "status": "deleted",
        "node": NODE_ID,
        "key": key,
        "version": delete_version
    }
