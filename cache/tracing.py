import atexit
import os
import sys
import threading

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
)
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor


SERVICE_NAME = "flashcache-api"

_provider = None
_provider_lock = threading.Lock()
_configured_apps = set()


def configure_tracing(app):
    global _provider

    with _provider_lock:
        app_id = id(app)

        if app_id in _configured_apps:
            return

        if _provider is None:
            resource = Resource.create({
                "service.name": SERVICE_NAME,
                "service.version": "1.0.0",
            })

            provider = TracerProvider(resource=resource)

            tracing_enabled = (
                os.getenv("FLASHCACHE_TRACING", "true").lower()
                == "true"
            )

            if tracing_enabled:
                # Use the original process stream instead of pytest's
                # temporary captured stdout stream.
                output_stream = sys.__stdout__ or sys.stderr

                exporter = ConsoleSpanExporter(
                    out=output_stream
                )

                processor = BatchSpanProcessor(exporter)
                provider.add_span_processor(processor)

            trace.set_tracer_provider(provider)
            _provider = provider

        FastAPIInstrumentor.instrument_app(app)
        _configured_apps.add(app_id)


def shutdown_tracing():
    global _provider

    with _provider_lock:
        if _provider is not None:
            _provider.shutdown()
            _provider = None

def flush_tracing():
    """Flush pending telemetry without shutting down the provider."""
    if _provider is not None:
        _provider.force_flush(timeout_millis=5000)
atexit.register(shutdown_tracing)


tracer = trace.get_tracer(SERVICE_NAME)