import threading


class MultiLevelCache:
    """L1 local cache backed by an L2 distributed cache."""

    def __init__(
        self,
        l1_cache,
        l2_cache,
        l1_ttl=5
    ):
        if l1_ttl <= 0:
            raise ValueError("l1_ttl must be positive")

        self.l1 = l1_cache
        self.l2 = l2_cache
        self.l1_ttl = l1_ttl

        self._lock = threading.Lock()

        self.stats = {
            "l1_hits": 0,
            "l2_hits": 0,
            "misses": 0,
            "writes": 0,
            "invalidations": 0
        }

    def get(self, key):
        key = str(key)

        value = self.l1.get(key)

        if value is not None:
            with self._lock:
                self.stats["l1_hits"] += 1
            return value

        value = self.l2.get(key)

        if value is not None:
            with self._lock:
                self.stats["l2_hits"] += 1

            self.l1.put(
                key,
                value,
                self.l1_ttl
            )

            return value

        with self._lock:
            self.stats["misses"] += 1

        return None

    def put(self, key, value, ttl=300):
        key = str(key)

        if ttl <= 0:
            raise ValueError("TTL must be positive")

        self.l2.put(key, value, ttl)

        self.l1.put(
            key,
            value,
            min(ttl, self.l1_ttl)
        )

        with self._lock:
            self.stats["writes"] += 1

    def delete(self, key):
        key = str(key)

        self.l1.delete(key)
        self.l2.delete(key)

        with self._lock:
            self.stats["invalidations"] += 1

    def size(self):
        return self.l2.size()

    def memory_bytes(self):
        return self.l1.memory_bytes()

    def get_stats(self):
        with self._lock:
            return dict(self.stats)
    
    def __getattr__(self, name):
        """Delegate distributed-cache operations to L2."""
        return getattr(self.l2, name)