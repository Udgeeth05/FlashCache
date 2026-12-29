
import json
import os
import time
import threading
import itertools
import urllib.error
import urllib.parse
import urllib.request

from cache.consistent_hash import ConsistentHashRing
from cache.versioning import version_provider


class NetworkDistributedCache:

    def __init__(
        self,
        node_urls=None,
        fallback_cache=None,
        replicas=2,
        timeout=2,
        version_source=None
    ):
        self.node_urls = [
            url.rstrip("/") for url in (node_urls or [])
        ]

        self.fallback_cache = fallback_cache
        self.replicas = max(
            0, min(replicas, max(0, len(self.node_urls) - 1))
        )

        self.timeout = timeout
        self.health_check_ttl = 2
        self._health_cache = {}

        self.ring = ConsistentHashRing(virtual_nodes=100)
        for node_url in self.node_urls:
            self.ring.add_node(node_url)

        self._status_lock = threading.Lock()
        self._replication_status = {}

        self._recovery_thread = None
        self._recovery_stop = threading.Event()
        self.recovery_interval = 5

        self.version_source = version_source
        self._local_versions = itertools.count(1)
        self._version_lock = threading.Lock()

    @classmethod
    def from_environment(cls, fallback_cache=None):
        raw_urls = os.getenv("FLASHCACHE_NODE_URLS", "")
        node_urls = [
            url.strip().rstrip("/")
            for url in raw_urls.split(",")
            if url.strip()
        ]

        return cls(
            node_urls=node_urls,
            fallback_cache=fallback_cache,
            version_source=version_provider
        )

    def _next_version(self):
        if self.version_source is not None:
            return int(self.version_source.next_version())

        with self._version_lock:
            return next(self._local_versions)

    def _request(self, method, url, body=None):
        data = None
        headers = {"Content-Type": "application/json"}

        if body is not None:
            data = json.dumps(body).encode("utf-8")

        request = urllib.request.Request(
            url,
            data=data,
            headers=headers,
            method=method
        )

        with urllib.request.urlopen(
            request,
            timeout=self.timeout
        ) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else {}

    def _cache_url(self, node, key):
        encoded = urllib.parse.quote(str(key), safe="")
        return f"{node}/cache/{encoded}"

    def _is_node_healthy(self, node):
        now = time.monotonic()
        cached = self._health_cache.get(node)

        if cached and now - cached["checked_at"] < self.health_check_ttl:
            return cached["healthy"]

        try:
            result = self._request("GET", f"{node}/health")
            healthy = result.get("status") == "healthy"
        except Exception:
            healthy = False

        self._health_cache[node] = {
            "healthy": healthy,
            "checked_at": now
        }
        return healthy

    def _ring_nodes_for_key(self, key):
        if not self.ring.sorted_hashes:
            return []

        key_hash = self.ring._hash(str(key))
        hashes = self.ring.sorted_hashes
        start_index = 0

        for index, hash_value in enumerate(hashes):
            if hash_value >= key_hash:
                start_index = index
                break

        selected = []
        seen = set()

        for offset in range(len(hashes)):
            index = (start_index + offset) % len(hashes)
            node = self.ring.ring[hashes[index]]

            if node not in seen:
                selected.append(node)
                seen.add(node)

        return selected

    def _get_replica_nodes(self, key):
        owners = self._ring_nodes_for_key(key)
        healthy = [
            node for node in owners
            if self._is_node_healthy(node)
        ]
        return healthy[:self.replicas + 1]

    def _get_node_version(self, node, key):
        encoded = urllib.parse.quote(str(key), safe="")
        result = self._request(
            "GET",
            f"{node}/internal/version/{encoded}"
        )
        return {
            "version": int(result.get("version", -1)),
            "deleted": bool(result.get("deleted", False))
        }

    def get(self, key):
        key = str(key)
        nodes = self._get_replica_nodes(key)

        best_version = -1
        best_value = None
        best_deleted = False
        found_state = False

        for node in nodes:
            try:
                result = self._request(
                    "GET",
                    self._cache_url(node, key)
                )
                version = int(result.get("version", 0))

                if version > best_version:
                    best_version = version
                    best_value = result.get("value")
                    best_deleted = False
                    found_state = True

            except urllib.error.HTTPError as error:
                if error.code != 404:
                    continue

                try:
                    state = self._get_node_version(node, key)
                    if state["version"] > best_version:
                        best_version = state["version"]
                        best_value = None
                        best_deleted = state["deleted"]
                        found_state = True
                except Exception:
                    continue

            except Exception:
                continue

        if found_state:
            return None if best_deleted else best_value

        if self.fallback_cache is not None:
            return self.fallback_cache.get(key)

        return None

    def put(self, key, value, ttl=300):
        key = str(key)
        version = self._next_version()

        owners = self._ring_nodes_for_key(key)
        desired_owners = owners[:self.replicas + 1]

        healthy_nodes = [
            node for node in desired_owners
            if self._is_node_healthy(node)
        ]

        successful = []
        failed = [
            node for node in desired_owners
            if node not in healthy_nodes
        ]

        for node in healthy_nodes:
            try:
                result = self._request(
                    "PUT",
                    self._cache_url(node, key),
                    {
                        "value": value,
                        "ttl": ttl,
                        "version": version
                    }
                )

                if result.get("status") in ("stored", "unchanged"):
                    successful.append(node)
                else:
                    failed.append(node)

            except Exception:
                failed.append(node)

        if not successful and self.fallback_cache is not None:
            self.fallback_cache.put(key, value, ttl)

        desired = len(desired_owners)

        with self._status_lock:
            self._replication_status[key] = {
                "version": version,
                "desired": desired,
                "successful": len(successful),
                "successful_nodes": successful,
                "failed_nodes": failed,
                "status": (
                    "replicated"
                    if len(successful) >= desired
                    else "under_replicated"
                )
            }

        return {
            "key": key,
            "version": version,
            "successful": len(successful),
            "desired": desired
        }

    def delete(self, key):
        key = str(key)
        version = self._next_version()

        owners = self._ring_nodes_for_key(key)
        desired_owners = owners[:self.replicas + 1]

        successful = []
        failed = []

        for node in desired_owners:
            if not self._is_node_healthy(node):
                failed.append(node)
                continue

            try:
                result = self._request(
                    "DELETE",
                    self._cache_url(node, key),
                    {"version": version}
                )

                if result.get("status") in ("deleted", "unchanged"):
                    successful.append(node)
                else:
                    failed.append(node)

            except Exception:
                failed.append(node)

        if self.fallback_cache is not None:
            self.fallback_cache.delete(key)

        desired = len(desired_owners)
        fully_deleted = len(successful) == desired

        with self._status_lock:
            self._replication_status[key] = {
                "version": version,
                "desired": desired,
                "successful": len(successful),
                "successful_nodes": successful,
                "failed_nodes": failed,
                "status": (
                    "replicated"
                    if fully_deleted
                    else "delete_pending_recovery"
                )
            }

        return {
            "key": key,
            "version": version,
            "successful": len(successful),
            "desired": desired,
            "status": (
                "deleted"
                if fully_deleted
                else "delete_pending_recovery"
            )
        }



    def repair_once(self):
        healthy_nodes = self.get_healthy_nodes()

        if not healthy_nodes:
            return {"scanned": 0, "repaired": 0, "failed": 0}

        latest = {}
        live_values = {}

        for source in healthy_nodes:
            try:
                result = self._request(
                    "GET",
                    f"{source}/internal/entries"
                )

                for key, state in result.get("versions", {}).items():
                    version = int(state.get("version", -1))
                    current = latest.get(key)

                    if current is None or version > current["version"]:
                        latest[key] = {
                            "version": version,
                            "deleted": bool(state.get("deleted", False))
                        }

                for entry in result.get("entries", []):
                    key = str(entry.get("key", ""))
                    version = int(entry.get("version", 0))
                    if not key:
                        continue

                    current = live_values.get(key)
                    if current is None or version > current["version"]:
                        live_values[key] = {
                            "version": version,
                            "value": entry.get("value"),
                            "ttl": int(entry.get("ttl", 0))
                        }

            except Exception:
                continue

        repaired = 0
        failed = 0

        for key, state in latest.items():
            version = state["version"]
            deleted = state["deleted"]

            value_entry = live_values.get(key)

            if not deleted and (
                value_entry is None
                or value_entry["version"] != version
                or value_entry["ttl"] <= 0
            ):
                continue

            owners = self._ring_nodes_for_key(key)

            for target in owners[:self.replicas + 1]:
                if not self._is_node_healthy(target):
                    continue

                try:
                    current = self._get_node_version(target, key)

                    if current["version"] >= version:
                        continue

                    if deleted:
                        self._request(
                            "DELETE",
                            self._cache_url(target, key),
                            {"version": version}
                        )
                    else:
                        self._request(
                            "PUT",
                            self._cache_url(target, key),
                            {
                                "value": value_entry["value"],
                                "ttl": value_entry["ttl"],
                                "version": version
                            }
                        )

                    repaired += 1

                except Exception:
                    failed += 1

        return {
            "scanned": len(latest),
            "repaired": repaired,
            "failed": failed
        }

    def _recovery_loop(self):
        while not self._recovery_stop.wait(self.recovery_interval):
            try:
                self.repair_once()
            except Exception:
                continue

    def start_recovery_worker(self):
        if not self.node_urls:
            return

        if self._recovery_thread and self._recovery_thread.is_alive():
            return

        self._recovery_stop.clear()
        self._recovery_thread = threading.Thread(
            target=self._recovery_loop,
            name="flashcache-replica-recovery",
            daemon=True
        )
        self._recovery_thread.start()

    def stop_recovery_worker(self):
        self._recovery_stop.set()

        if self._recovery_thread and self._recovery_thread.is_alive():
            self._recovery_thread.join(timeout=3)

        self._recovery_thread = None

    def get_replication_status(self):
        with self._status_lock:
            records = self._replication_status.copy()

        return {
            "tracked_keys": len(records),
            "under_replicated_keys": sum(
                1 for item in records.values()
                if item["status"] != "replicated"
            ),
            "records": records
        }

    def get_node(self, key):
        return self.ring.get_node(str(key))

    def get_nodes(self):
        return list(self.node_urls)

    def get_healthy_nodes(self):
        return [
            node for node in self.node_urls
            if self._is_node_healthy(node)
        ]

    def size(self):
        total = 0
        for node in self.node_urls:
            try:
                result = self._request("GET", f"{node}/node")
                total += int(result.get("cache_size", 0))
            except Exception:
                continue

        if total == 0 and self.fallback_cache is not None:
            return self.fallback_cache.size()
        return total

    def memory_bytes(self):
        total = 0
        for node in self.node_urls:
            try:
                result = self._request("GET", f"{node}/node")
                total += int(result.get("memory_bytes", 0))
            except Exception:
                continue

        if total == 0 and self.fallback_cache is not None:
            return self.fallback_cache.memory_bytes()
        return total
