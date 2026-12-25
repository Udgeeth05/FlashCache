
import threading

from sqlalchemy import text

from database import engine


class PostgresVersionProvider:
    """Generates globally increasing versions using PostgreSQL."""

    SEQUENCE_NAME = "flashcache_write_version_seq"

    def __init__(self):
        self._initialized = False
        self._lock = threading.Lock()

    def _ensure_sequence(self):
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return

            with engine.begin() as connection:
                connection.execute(
                    text(
                        f"CREATE SEQUENCE IF NOT EXISTS "
                        f"{self.SEQUENCE_NAME} START WITH 1"
                    )
                )

            self._initialized = True

    def next_version(self):
        self._ensure_sequence()

        with engine.connect() as connection:
            result = connection.execute(
                text(
                    f"SELECT nextval('{self.SEQUENCE_NAME}')"
                )
            )
            return int(result.scalar_one())


version_provider = PostgresVersionProvider()
