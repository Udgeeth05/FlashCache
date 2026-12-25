
import math
import threading
import time
from collections import deque

from database import SessionLocal
from models import PredictionHistory


class PredictiveWarmer:

    def __init__(
        self,
        max_keys=10,
        decay_rate=0.01,
        history_limit=200,
        window_seconds=60,
        max_tracked_keys=10000,
        persist=False,
        load_on_init=True,
    ):
        self.max_keys = max_keys
        self.decay_rate = decay_rate
        self.history_limit = history_limit
        self.window_seconds = window_seconds
        self.max_tracked_keys = max_tracked_keys
        self.persist = persist

        self.accesses = {}
        self.predicted_keys = set()

        self.prediction_total = 0
        self.prediction_hits = 0
        self.persistence_errors = 0

        self.lock = threading.RLock()

        if self.persist and load_on_init:
            self.load_history()

    def load_history(self):
        if not self.persist:
            return 0

        db = SessionLocal()

        try:
            rows = (
                db.query(PredictionHistory)
                .order_by(PredictionHistory.last_access.desc())
                .limit(self.max_tracked_keys)
                .all()
            )

            with self.lock:
                for row in rows:
                    timestamps = row.access_timestamps or []

                    self.accesses[row.key] = {
                        "count": row.access_count,
                        "first_access": row.first_access,
                        "last_access": row.last_access,
                        "history": deque(
                            timestamps[-self.history_limit:],
                            maxlen=self.history_limit,
                        ),
                    }

            return len(rows)

        except Exception:
            with self.lock:
                self.persistence_errors += 1
            return 0

        finally:
            db.close()

    def _persist_access(
        self,
        key,
        count,
        first_access,
        last_access,
        timestamps,
    ):
        if not self.persist:
            return

        db = SessionLocal()

        try:
            row = db.get(PredictionHistory, key)

            if row is None:
                row = PredictionHistory(
                    key=key,
                    access_count=count,
                    first_access=first_access,
                    last_access=last_access,
                    access_timestamps=timestamps,
                )
                db.add(row)
            else:
                row.access_count = count
                row.first_access = first_access
                row.last_access = last_access
                row.access_timestamps = timestamps

            db.commit()

        except Exception:
            db.rollback()

            with self.lock:
                self.persistence_errors += 1

        finally:
            db.close()

    def record_access(self, key):
        key = str(key)
        now = time.time()

        with self.lock:
            if key not in self.accesses:

                if len(self.accesses) >= self.max_tracked_keys:
                    oldest = min(
                        self.accesses,
                        key=lambda k: self.accesses[k]["last_access"],
                    )
                    self.accesses.pop(oldest, None)

                self.accesses[key] = {
                    "count": 0,
                    "first_access": now,
                    "last_access": now,
                    "history": deque(
                        maxlen=self.history_limit
                    ),
                }

            info = self.accesses[key]

            info["count"] += 1
            info["last_access"] = now
            info["history"].append(now)

            if key in self.predicted_keys:
                self.prediction_hits += 1
                self.predicted_keys.discard(key)

            count = info["count"]
            first_access = info["first_access"]
            last_access = info["last_access"]
            timestamps = list(info["history"])

        self._persist_access(
            key,
            count,
            first_access,
            last_access,
            timestamps,
        )

    def _recent_count(self, info, now):
        cutoff = now - self.window_seconds

        return sum(
            1
            for timestamp in info["history"]
            if timestamp >= cutoff
        )

    def _calculate_score(self, info, now=None):
        now = now or time.time()

        age = max(0, now - info["last_access"])
        recency = math.exp(-self.decay_rate * age)

        frequency = math.log1p(info["count"])
        recent = self._recent_count(info, now)

        older_cutoff = now - (2 * self.window_seconds)

        older = sum(
            1
            for timestamp in info["history"]
            if older_cutoff <= timestamp < now - self.window_seconds
        )

        momentum = max(0, recent - older)

        return (
            0.45 * frequency * recency
            + 0.35 * recent
            + 0.20 * momentum
        )

    def get_hot_keys(self):
        now = time.time()

        with self.lock:
            scored = [
                (key, self._calculate_score(info, now))
                for key, info in self.accesses.items()
            ]

            scored.sort(
                key=lambda item: item[1],
                reverse=True,
            )

            selected = [
                key
                for key, score in scored[:self.max_keys]
                if score > 0
            ]

            self.predicted_keys = set(selected)
            self.prediction_total += len(selected)

            return selected

    def get_scores(self):
        now = time.time()

        with self.lock:
            return {
                key: self._calculate_score(info, now)
                for key, info in self.accesses.items()
            }

    def get_access_counts(self):
        with self.lock:
            return {
                key: info["count"]
                for key, info in self.accesses.items()
            }

    def get_last_access_times(self):
        with self.lock:
            return {
                key: info["last_access"]
                for key, info in self.accesses.items()
            }

    def get_prediction_stats(self):
        with self.lock:
            return {
                "tracked_keys": len(self.accesses),
                "currently_predicted": len(self.predicted_keys),
                "prediction_total": self.prediction_total,
                "prediction_hits": self.prediction_hits,
                "prediction_hit_rate": (
                    round(
                        self.prediction_hits / self.prediction_total,
                        4,
                    )
                    if self.prediction_total
                    else 0
                ),
                "persistence_errors": self.persistence_errors,
                "window_seconds": self.window_seconds,
            }

    def remove(self, key):
        key = str(key)

        with self.lock:
            self.accesses.pop(key, None)
            self.predicted_keys.discard(key)

        if not self.persist:
            return

        db = SessionLocal()

        try:
            row = db.get(PredictionHistory, key)

            if row is not None:
                db.delete(row)
                db.commit()

        except Exception:
            db.rollback()

            with self.lock:
                self.persistence_errors += 1

        finally:
            db.close()

    def clear(self):
        with self.lock:
            self.accesses.clear()
            self.predicted_keys.clear()
            self.prediction_total = 0
            self.prediction_hits = 0

        if not self.persist:
            return

        db = SessionLocal()

        try:
            db.query(PredictionHistory).delete()
            db.commit()

        except Exception:
            db.rollback()

            with self.lock:
                self.persistence_errors += 1

        finally:
            db.close()

    def size(self):
        with self.lock:
            return len(self.accesses)
