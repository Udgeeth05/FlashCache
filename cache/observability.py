
import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from metrics import metrics
from fastapi import Request


class JSONFormatter(logging.Formatter):
    """Format application logs as structured JSON."""

    def format(self, record):
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        optional_fields = [
            "request_id",
            "method",
            "path",
            "status_code",
            "duration_ms",
        ]

        for field in optional_fields:
            if hasattr(record, field):
                payload[field] = getattr(record, field)

        if record.exc_info:
            payload["exception"] = self.formatException(
                record.exc_info
            )

        return json.dumps(payload, default=str)


logger = logging.getLogger("flashcache.access")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)


def install_request_middleware(app):
    """Add request IDs and structured HTTP access logging."""

    @app.middleware("http")
    async def request_observability(request: Request, call_next):

        supplied_id = request.headers.get("X-Request-ID", "")

        request_id = (
            supplied_id
            if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", supplied_id)
            else str(uuid.uuid4())
        )

        request.state.request_id = request_id

        start_time = time.perf_counter()
        status_code = 500

        try:
            response = await call_next(request)

            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id

            return response

        except Exception:
            logger.exception(
                "Unhandled request exception",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                },
            )
            raise

        finally:
            duration = time.perf_counter() - start_time

            metrics.record_http_request(
                duration,
                status_code
            )

            duration_ms = round(duration * 1000, 2)

            logger.info(
                "HTTP request completed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )