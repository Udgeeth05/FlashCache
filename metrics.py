
import math
import threading
import time
from collections import deque

from prometheus_client import Counter, Gauge, Histogram


class CacheMetrics:

    def __init__(self):
        self.lock = threading.Lock()

        # Cache-operation latency history
        self.latencies = deque(maxlen=10000)

        # HTTP request timestamps and latency history
        self.http_timestamps = deque()
        self.http_latencies = deque(maxlen=10000)

        self.requests = Counter(
            "flashcache_requests_total",
            "Total cache operations recorded"
        )

        self.hits = Counter(
            "flashcache_hits_total",
            "Total cache hits"
        )

        self.misses = Counter(
            "flashcache_misses_total",
            "Total cache misses"
        )

        self.errors = Counter(
            "flashcache_errors_total",
            "Total cache errors"
        )

        self.evictions = Counter(
            "flashcache_evictions_total",
            "Total cache evictions"
        )

        self.http_requests = Counter(
            "flashcache_http_requests_total",
            "Total HTTP requests"
        )

        self.http_errors = Counter(
            "flashcache_http_errors_total",
            "HTTP requests with 5xx responses"
        )

        self.cache_size = Gauge(
            "flashcache_cache_size",
            "Current number of cached entries"
        )

        self.memory_bytes = Gauge(
            "flashcache_memory_bytes",
            "Approximate cache memory usage"
        )

        self.hit_ratio = Gauge(
            "flashcache_hit_ratio",
            "Cache hit ratio"
        )

        self.p99_latency = Gauge(
            "flashcache_p99_latency_ms",
            "Cache operation P99 latency"
        )

        self.request_latency = Histogram(
            "flashcache_request_latency_seconds",
            "Cache operation latency",
            buckets=(
                0.0005, 0.001, 0.0025, 0.005,
                0.01, 0.025, 0.05, 0.1,
                0.25, 0.5, 1.0, 2.5, 5.0
            )
        )

        self.http_request_latency = Histogram(
            "flashcache_http_request_latency_seconds",
            "HTTP request latency",
            buckets=(
                0.0005, 0.001, 0.0025, 0.005,
                0.01, 0.025, 0.05, 0.1,
                0.25, 0.5, 1.0, 2.5, 5.0
            )
        )

    @staticmethod
    def percentile(values, percent):
        if not values:
            return 0.0

        ordered = sorted(values)
        index = max(
            0,
            math.ceil(percent * len(ordered)) - 1
        )

        return round(ordered[index] * 1000, 3)

    def record_request(self, latency):
        self.requests.inc()
        self.request_latency.observe(latency)

        with self.lock:
            self.latencies.append(latency)
            values = list(self.latencies)

        self.p99_latency.set(
            self.percentile(values, 0.99)
        )

    def record_hit(self, latency):
        self.hits.inc()
        self.record_request(latency)
        self._update_hit_ratio()

    def record_miss(self, latency):
        self.misses.inc()
        self.record_request(latency)
        self._update_hit_ratio()

    def record_http_request(self, latency, status_code):
        now = time.monotonic()

        self.http_requests.inc()
        self.http_request_latency.observe(latency)

        if status_code >= 500:
            self.http_errors.inc()

        with self.lock:
            self.http_timestamps.append(now)
            self.http_latencies.append(latency)

            cutoff = now - 60

            while (
                self.http_timestamps
                and self.http_timestamps[0] < cutoff
            ):
                self.http_timestamps.popleft()

            values = list(self.http_latencies)
            requests_per_second = (
                len(self.http_timestamps) / 60
            )

        return requests_per_second

    def _update_hit_ratio(self):
        total = self.hits._value.get() + self.misses._value.get()

        self.hit_ratio.set(
            self.hits._value.get() / total if total else 0
        )

    def record_error(self):
        self.errors.inc()

    def record_eviction(self, count=1):
        self.evictions.inc(count)

    def update_cache_size(self, size):
        self.cache_size.set(size)

    def update_memory_bytes(self, size):
        self.memory_bytes.set(size)

    def get_stats(self):
        with self.lock:
            cache_values = list(self.latencies)
            http_values = list(self.http_latencies)

            now = time.monotonic()
            cutoff = now - 60

            while (
                self.http_timestamps
                and self.http_timestamps[0] < cutoff
            ):
                self.http_timestamps.popleft()

            http_count = len(self.http_timestamps)

        cache_average = (
            sum(cache_values) / len(cache_values) * 1000
            if cache_values else 0
        )

        http_average = (
            sum(http_values) / len(http_values) * 1000
            if http_values else 0
        )

        total = self.hits._value.get() + self.misses._value.get()

        return {
            "requests": int(self.requests._value.get()),
            "hits": int(self.hits._value.get()),
            "misses": int(self.misses._value.get()),
            "errors": int(self.errors._value.get()),
            "evictions": int(self.evictions._value.get()),

            "hit_ratio": (
                self.hits._value.get() / total if total else 0
            ),

            "average_latency_ms": round(cache_average, 3),
            "p50_latency_ms": self.percentile(cache_values, 0.50),
            "p95_latency_ms": self.percentile(cache_values, 0.95),
            "p99_latency_ms": self.percentile(cache_values, 0.99),

            "http_requests": int(self.http_requests._value.get()),
            "http_errors": int(self.http_errors._value.get()),
            "requests_per_second": round(
                len(self.http_timestamps) / 60, 3
            ),

            "http_average_latency_ms": round(http_average, 3),
            "http_p50_latency_ms": self.percentile(http_values, 0.50),
            "http_p95_latency_ms": self.percentile(http_values, 0.95),
            "http_p99_latency_ms": self.percentile(http_values, 0.99)
        }


metrics = CacheMetrics()
