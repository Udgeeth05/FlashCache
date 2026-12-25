
import threading
import time


class CacheWarmer:
    def __init__(self, cache):
        self.cache = cache
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.RLock()

        self.stats = {
            "runs": 0,
            "warmed": 0,
            "skipped": 0,
            "failed": 0,
            "last_run": None,
            "last_error": None,
        }

    def warm(self, keys, loader, ttl=60):
        warmed = 0
        skipped = 0
        failed = 0

        for key in keys:
            key = str(key)

            try:
                if self.cache.get(key) is not None:
                    skipped += 1
                    continue

                value = loader(key)

                if value is None:
                    failed += 1
                    continue

                self.cache.put(key, value, ttl=ttl)
                warmed += 1

            except Exception:
                failed += 1

        result = {
            "warmed": warmed,
            "skipped": skipped,
            "failed": failed,
        }

        with self._lock:
            self.stats["runs"] += 1
            self.stats["warmed"] += warmed
            self.stats["skipped"] += skipped
            self.stats["failed"] += failed
            self.stats["last_run"] = time.time()

        return result

    def _run_scheduler(self, predictor, loader, interval, ttl):
        while not self._stop_event.is_set():
            try:
                hot_keys = predictor.get_hot_keys()

                if hot_keys:
                    self.warm(
                        keys=hot_keys,
                        loader=loader,
                        ttl=ttl,
                    )

            except Exception as exc:
                with self._lock:
                    self.stats["last_error"] = str(exc)

            self._stop_event.wait(interval)

    def start(self, predictor, loader, interval=15, ttl=60):
        if self._thread and self._thread.is_alive():
            return

        self._stop_event.clear()

        self._thread = threading.Thread(
            target=self._run_scheduler,
            args=(predictor, loader, interval, ttl),
            name="flashcache-predictive-warmer",
            daemon=True,
        )

        self._thread.start()

    def stop(self):
        self._stop_event.set()

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)

        self._thread = None

    def get_stats(self):
        with self._lock:
            return dict(self.stats)
