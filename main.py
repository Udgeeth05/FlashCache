from dotenv import load_dotenv

load_dotenv()
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import Response
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from sqlalchemy import text
from cache.multi_level_cache import MultiLevelCache
from cache.engine import CacheEngine
from cache.singleflight import SingleFlight
from cache.circuit_breaker import CircuitBreaker
from cache.cache_warmer import CacheWarmer
from cache.predictive_warmer import PredictiveWarmer
from cache.security import SecurityManager
from cache.rate_limiter import TokenBucket
from cache.persistence import CachePersistence
from cache.negative_cache import NegativeCache
from cache.network_distributed_cache import NetworkDistributedCache
from cache.api import (
    router as cache_router,
    idle_eviction,
    configure_cache_backend,
)
from cache.tracing import configure_tracing, tracer, flush_tracing
from cache.observability import install_request_middleware

from database import SessionLocal, Base, engine
from models import Product, PredictionHistory
from metrics import metrics


# ---------------------------------------------------------
# CACHE CONFIGURATION
# ---------------------------------------------------------

persistence = CachePersistence(directory="data")

# Local cache is retained as a fallback.
cache = CacheEngine(
    capacity=100,
    policy="LRU",
    persistence=persistence
)

# Distributed cache connects to configured nodes.
# Falls back to the local cache when node URLs are absent.
network_product_cache = NetworkDistributedCache.from_environment(
    fallback_cache=cache
)

l1_cache = CacheEngine(
    capacity=500,
    policy="LRU"
)

product_cache = MultiLevelCache(
    l1_cache=l1_cache,
    l2_cache=network_product_cache,
    l1_ttl=5
)

# Make public /v1/cache endpoints use this same multi-level/distributed backend.
configure_cache_backend(product_cache)

singleflight = SingleFlight()

circuit_breaker = CircuitBreaker(
    failure_threshold=3,
    recovery_timeout=10
)

cache_warmer = CacheWarmer(product_cache)

# Persistent prediction history is loaded during application startup,
# after the database tables have been created.
predictive_warmer = PredictiveWarmer(
    max_keys=10,
    persist=True,
    load_on_init=False
)

security = SecurityManager()

rate_limiter = TokenBucket(
    capacity=10,
    refill_rate=5
)

negative_cache = NegativeCache(
    ttl=30,
    capacity=10000
)


# ---------------------------------------------------------
# APPLICATION LIFESPAN
# ---------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure registered SQLAlchemy models have tables.
    Base.metadata.create_all(bind=engine)

    # Load persisted predictive access history after table creation.
    predictive_warmer.load_history()

    idle_eviction.start()
    product_cache.start_recovery_worker()

    try:
        yield
    finally:
        product_cache.stop_recovery_worker()
        idle_eviction.stop()
        flush_tracing()


# ---------------------------------------------------------
# FASTAPI APPLICATION
# ---------------------------------------------------------

app = FastAPI(
    title="FlashCache API",
    version="1.0.0",
    lifespan=lifespan
)

install_request_middleware(app)
app.include_router(cache_router)
configure_tracing(app)


# ---------------------------------------------------------
# AUTHENTICATION AND REQUEST VALIDATION
# ---------------------------------------------------------

def require_scope(
    authorization: str | None,
    required_scope: str
):
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Missing API token"
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization format"
        )

    token = authorization[7:]

    if not security.has_scope(token, required_scope):
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions"
        )


def check_rate_limit(request: Request):
    client_id = (
        request.client.host
        if request.client
        else "unknown"
    )

    if not rate_limiter.allow(client_id):
        metrics.record_error()

        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded"
        )


def require_tenant(
    tenant_id: str | None,
    namespace: str | None
):
    if not tenant_id:
        raise HTTPException(
            status_code=400,
            detail="Missing X-Tenant-ID"
        )

    if not namespace:
        raise HTTPException(
            status_code=400,
            detail="Missing X-Namespace"
        )

    if len(tenant_id) > 64:
        raise HTTPException(
            status_code=400,
            detail="Invalid tenant ID"
        )

    if len(namespace) > 64:
        raise HTTPException(
            status_code=400,
            detail="Invalid namespace"
        )


def build_cache_key(
    tenant_id: str,
    namespace: str,
    key: str
) -> str:
    return f"{tenant_id}:{namespace}:{key}"


def require_hmac(
    request: Request,
    tenant_id: str,
    namespace: str,
    signature: str | None
):
    message = (
        f"{request.method}:"
        f"{request.url.path}:"
        f"{tenant_id}:"
        f"{namespace}"
    )

    if not security.validate_hmac(message, signature):
        raise HTTPException(
            status_code=401,
            detail="Invalid HMAC signature"
        )


# ---------------------------------------------------------
# COMMON RESPONSE / DATABASE HELPERS
# ---------------------------------------------------------

def get_product_data(product: Product):
    return {
        "id": product.id,
        "name": product.name,
        "price": product.price,
        "category": product.category
    }


def get_product_from_database(product_id: int):
    db = SessionLocal()

    try:
        product = (
            db.query(Product)
            .filter(Product.id == product_id)
            .first()
        )

        if product is None:
            return None

        return get_product_data(product)

    finally:
        db.close()


# ---------------------------------------------------------
# BASIC HEALTH ENDPOINTS
# ---------------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "FlashCache is running",
        "version": "1.0.0",
        "status": "healthy"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.get("/ready")
def readiness():
    db = None

    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected"
        }

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )

    finally:
        if db is not None:
            db.close()


# ---------------------------------------------------------
# PRODUCT API - CACHE ASIDE + DISTRIBUTED CACHE
# ---------------------------------------------------------

@app.get("/product/{product_id}")
def get_product(
    product_id: int,
    request: Request,
    authorization: str | None = Header(default=None),
    tenant_id: str | None = Header(
        default=None,
        alias="X-Tenant-ID"
    ),
    namespace: str | None = Header(
        default=None,
        alias="X-Namespace"
    ),
    signature: str | None = Header(
        default=None,
        alias="X-Signature"
    )
):
    with tracer.start_as_current_span(
        "flashcache.get_product"
    ) as span:

        span.set_attribute(
            "flashcache.product_id",
            product_id
        )
        span.set_attribute(
            "flashcache.tenant",
            tenant_id or ""
        )
        span.set_attribute(
            "flashcache.namespace",
            namespace or ""
        )

        check_rate_limit(request)
        require_scope(authorization, "read")
        require_tenant(tenant_id, namespace)

        require_hmac(
            request,
            tenant_id,
            namespace,
            signature
        )

        start_time = time.perf_counter()

        key = build_cache_key(
            tenant_id,
            namespace,
            str(product_id)
        )

        # Record access for predictive caching.
        predictive_warmer.record_access(key)

        # Check negative cache first.
        if negative_cache.contains(key):
            span.set_attribute(
                "flashcache.cache_result",
                "negative_hit"
            )

            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        # Distributed cache lookup.
        with tracer.start_as_current_span(
            "flashcache.distributed_cache_get"
        ):
            cached_product = product_cache.get(key)

        # Cache hit.
        if cached_product is not None:
            span.set_attribute(
                "flashcache.cache_result",
                "hit"
            )

            span.set_attribute(
                "flashcache.cache_node",
                product_cache.get_node(key) or ""
            )

            latency = time.perf_counter() - start_time

            metrics.record_hit(latency)
            metrics.update_cache_size(product_cache.size())
            metrics.update_memory_bytes(
                product_cache.memory_bytes()
            )

            return {
                "source": "cache",
                "tenant": tenant_id,
                "namespace": namespace,
                "node": product_cache.get_node(key),
                "data": cached_product
            }

        # Cache miss.
        span.set_attribute(
            "flashcache.cache_result",
            "miss"
        )

        if not circuit_breaker.allow_request():
            metrics.record_error()

            raise HTTPException(
                status_code=503,
                detail="Database temporarily unavailable"
            )

        def load_from_database():
            with tracer.start_as_current_span(
                "flashcache.database_load"
            ):
                product_data = get_product_from_database(
                    product_id
                )

                if product_data is None:
                    negative_cache.add(key)
                    return None

                negative_cache.remove(key)

                with tracer.start_as_current_span(
                    "flashcache.distributed_cache_put"
                ):
                    product_cache.put(
                        key,
                        product_data,
                        ttl=60
                    )

                return product_data

        try:
            with tracer.start_as_current_span(
                "flashcache.singleflight"
            ):
                product_data = singleflight.do(
                    key,
                    load_from_database
                )

            circuit_breaker.record_success()

        except Exception:
            circuit_breaker.record_failure()
            metrics.record_error()

            raise HTTPException(
                status_code=503,
                detail="Database temporarily unavailable"
            )

        latency = time.perf_counter() - start_time

        metrics.record_miss(latency)
        metrics.update_cache_size(product_cache.size())
        metrics.update_memory_bytes(
            product_cache.memory_bytes()
        )

        if product_data is None:
            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        return {
            "source": "database",
            "tenant": tenant_id,
            "namespace": namespace,
            "node": product_cache.get_node(key),
            "data": product_data
        }


# ---------------------------------------------------------
# PREDICTIVE CACHE WARMING
# ---------------------------------------------------------

@app.post("/warm")
def warm_cache(
    request: Request,
    authorization: str | None = Header(default=None),
    tenant_id: str | None = Header(
        default=None,
        alias="X-Tenant-ID"
    ),
    namespace: str | None = Header(
        default=None,
        alias="X-Namespace"
    ),
    signature: str | None = Header(
        default=None,
        alias="X-Signature"
    )
):
    check_rate_limit(request)
    require_scope(authorization, "write")
    require_tenant(tenant_id, namespace)

    require_hmac(
        request,
        tenant_id,
        namespace,
        signature
    )

    if not circuit_breaker.allow_request():
        metrics.record_error()

        raise HTTPException(
            status_code=503,
            detail="Database temporarily unavailable"
        )

    # Only warm keys belonging to this tenant and namespace.
    prefix = f"{tenant_id}:{namespace}:"

    hot_keys = [
        key
        for key in predictive_warmer.get_hot_keys()
        if key.startswith(prefix)
    ]

    def load_product(key):
        try:
            product_id = int(key.split(":")[-1])
        except (ValueError, IndexError):
            return None

        return get_product_from_database(product_id)

    try:
        result = cache_warmer.warm(
            keys=hot_keys,
            loader=load_product,
            ttl=60
        )

        circuit_breaker.record_success()

        metrics.update_cache_size(product_cache.size())
        metrics.update_memory_bytes(
            product_cache.memory_bytes()
        )

        return {
            "predicted_keys": hot_keys,
            "warming": result
        }

    except Exception:
        circuit_breaker.record_failure()
        metrics.record_error()

        raise HTTPException(
            status_code=503,
            detail="Cache warming failed"
        )


# ---------------------------------------------------------
# PREDICTION API
# ---------------------------------------------------------

@app.get("/predict")
def get_predictions(
    request: Request,
    authorization: str | None = Header(default=None),
    tenant_id: str | None = Header(
        default=None,
        alias="X-Tenant-ID"
    ),
    namespace: str | None = Header(
        default=None,
        alias="X-Namespace"
    ),
    signature: str | None = Header(
        default=None,
        alias="X-Signature"
    )
):
    check_rate_limit(request)
    require_scope(authorization, "read")
    require_tenant(tenant_id, namespace)

    require_hmac(
        request,
        tenant_id,
        namespace,
        signature
    )

    prefix = f"{tenant_id}:{namespace}:"

    all_hot_keys = predictive_warmer.get_hot_keys()
    all_access_counts = predictive_warmer.get_access_counts()
    all_scores = predictive_warmer.get_scores()

    hot_keys = [
        key for key in all_hot_keys
        if key.startswith(prefix)
    ]

    access_counts = {
        key: count
        for key, count in all_access_counts.items()
        if key.startswith(prefix)
    }

    scores = {
        key: score
        for key, score in all_scores.items()
        if key.startswith(prefix)
    }

    return {
        "prediction_stats": (
            predictive_warmer.get_prediction_stats()
        ),
        "tenant": tenant_id,
        "namespace": namespace,
        "hot_keys": hot_keys,
        "access_counts": access_counts,
        "scores": scores
    }


# ---------------------------------------------------------
# CACHE STATISTICS
# ---------------------------------------------------------

@app.get("/stats")
def get_stats(
    request: Request,
    authorization: str | None = Header(default=None),
    tenant_id: str | None = Header(
        default=None,
        alias="X-Tenant-ID"
    ),
    namespace: str | None = Header(
        default=None,
        alias="X-Namespace"
    ),
    signature: str | None = Header(
        default=None,
        alias="X-Signature"
    )
):
    check_rate_limit(request)
    require_scope(authorization, "read")
    require_tenant(tenant_id, namespace)

    require_hmac(
        request,
        tenant_id,
        namespace,
        signature
    )

    metrics.update_cache_size(product_cache.size())
    metrics.update_memory_bytes(
        product_cache.memory_bytes()
    )

    return {
        **metrics.get_stats(),
        "distributed_nodes": product_cache.get_nodes(),
        "healthy_nodes": product_cache.get_healthy_nodes(),
        "replication": product_cache.get_replication_status()
    }


# ---------------------------------------------------------
# PROMETHEUS METRICS
# ---------------------------------------------------------

@app.get("/metrics")
def metrics_endpoint():
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )