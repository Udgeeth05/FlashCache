
import threading
import time


class IdleEvictionManager:
    def __init__(
        self,
        delete_callback,
        idle_timeout=600,
        check_interval=60,
    ):
        if idle_timeout <= 0 or check_interval <= 0:
            raise ValueError("Timeouts must be positive")

        self.delete_callback = delete_callback
        self.idle_timeout = idle_timeout
        self.check_interval = check_interval

        self.entries = {}
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = None

    def start(self):
        """Start the cleanup worker exactly once."""
        with self.lock:
            if self.thread and self.thread.is_alive():
                return

            self.stop_event.clear()
            self.thread = threading.Thread(
                target=self._cleanup_loop,
                daemon=True,
                name="flashcache-idle-eviction",
            )
            self.thread.start()

    def track(self, key):
        key = str(key)
        now = time.time()

        with self.lock:
            if key not in self.entries:
                self.entries[key] = {
                    "last_access": now,
                    "access_count": 1,
                }
            else:
                self.entries[key]["last_access"] = now
                self.entries[key]["access_count"] += 1

    def remove(self, key):
        with self.lock:
            self.entries.pop(str(key), None)

    def get_idle_keys(self):
        now = time.time()

        with self.lock:
            return [
                key
                for key, info in self.entries.items()
                if now - info["last_access"] >= self.idle_timeout
            ]

    def get_status(self):
        now = time.time()

        with self.lock:
            return {
                key: {
                    "last_access": info["last_access"],
                    "access_count": info["access_count"],
                    "idle_seconds": now - info["last_access"],
                }
                for key, info in self.entries.items()
            }

    def cleanup(self):
        idle_keys = self.get_idle_keys()
        evicted = 0

        for key in idle_keys:
            try:
                self.delete_callback(key)
                self.remove(key)
                evicted += 1
            except Exception:
                continue

        return evicted

    def _cleanup_loop(self):
        while not self.stop_event.wait(self.check_interval):
            self.cleanup()

    def stop(self):
        self.stop_event.set()

        thread = self.thread
        if thread and thread.is_alive():
            thread.join(timeout=5)

        if thread and not thread.is_alive():
            self.thread = None
