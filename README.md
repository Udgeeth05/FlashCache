# FlashCache

### Intelligent Distributed Application Cache

FlashCache is a Python-based distributed caching system designed to reduce repeated database access, improve application response times, and intelligently manage frequently accessed data.

It combines an in-memory cache engine, distributed cache nodes, PostgreSQL integration, adaptive eviction, predictive cache warming, and monitoring capabilities.

**Repository:** [U d g e e t h / FlashCache](https://github.com/Udgeeth05/FlashCache)

---

## Key Features

- **Multiple eviction policies:** LRU, LFU and ARC.
- **TTL-based expiration:** Automatically expires cached entries.
- **Idle-time eviction:** Removes inactive entries.
- **Distributed caching:** Uses multiple cache nodes.
- **Consistent hashing:** Distributes keys across nodes.
- **Replication:** Stores entries across multiple nodes.
- **Failover and recovery:** Repairs under-replicated entries when nodes return.
- **Cache-aside pattern:** Retrieves missing data from PostgreSQL.
- **Predictive cache warming:** Analyzes access patterns to identify frequently accessed keys.
- **Singleflight:** Helps prevent duplicate concurrent database loads.
- **Circuit breaker:** Limits repeated requests to an unhealthy dependency.
- **Negative caching:** Temporarily caches missing results.
- **Multi-tenancy and namespaces:** Separates cache keys by tenant and namespace.
- **Security:** API token scopes, HMAC validation and rate limiting.
- **Observability:** Request tracing, structured logs and Prometheus metrics.
- **Docker support:** Runs the API, cache nodes and PostgreSQL together.

## Architecture

```text
                  Application
                       |
                       v
                 FlashCache API
                       |
          +------------+------------+
          |            |            |
          v            v            v
       Security    Singleflight   Prediction
          |            |            |
          +------------+------------+
                       |
                       v
                Distributed Cache
                       |
              Consistent Hashing
                       |
          +------------+------------+
          |            |            |
          v            v            v
        Node 1       Node 2       Node 3
          |            |            |
          +------------+------------+
                       |
                 PostgreSQL
                 Cache Miss
```

The API uses a cache-aside workflow:

1. Receive an application request.
2. Validate authentication and tenant information.
3. Check the cache.
4. Return cached data on a hit.
5. Query PostgreSQL on a miss.
6. Store the retrieved data in the distributed cache.
7. Return the result.

## Technology Stack

| Component | Technology |
|---|---|
| Backend API | Python, FastAPI |
| Cache engine | Python |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Distribution | Consistent Hashing |
| Monitoring | Prometheus |
| Tracing | OpenTelemetry |
| Containerization | Docker, Docker Compose |
| Testing | Pytest |

## Getting Started

### Prerequisites

- Python 3.11 or later
- Docker Desktop
- Docker Compose
- Git

### 1. Clone the repository

```bash
git clone https://github.com/Udgeeth05/FlashCache.git
cd FlashCache
```

### 2. Configure environment variables

Create your local `.env` file using `.env.example`.

Review the database connection and security configuration before starting the application.

Never commit your `.env` file or production secrets.

### 3. Start FlashCache

```bash
docker compose up -d --build
```

### 4. Check running services

```bash
docker compose ps
```

### 5. Verify the API

```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

API documentation:

```text
http://localhost:8000/docs
```

## API Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/` | GET | API information |
| `/health` | GET | Health check |
| `/ready` | GET | Database readiness |
| `/product/{product_id}` | GET | Retrieve product using cache-aside |
| `/predict` | GET | Retrieve predicted hot keys |
| `/warm` | POST | Warm predicted cache entries |
| `/stats` | GET | Cache and distributed-node statistics |
| `/metrics` | GET | Prometheus metrics |

Protected endpoints require the appropriate bearer token, tenant and namespace headers, and a valid HMAC signature.

## Distributed Caching

FlashCache supports multiple cache nodes and replica placement through consistent hashing.

The current Docker configuration runs three cache nodes.

When a node becomes unavailable, writes can continue on available replicas if at least one target node is reachable. When the unavailable node returns, the recovery mechanism can repair missing replicas.

## Predictive Cache Warming

FlashCache maintains access history and uses frequency, recency and access momentum to score keys.

The prediction workflow is:

```text
Request History
      |
      v
Access Pattern Analysis
      |
      v
Hot Key Scoring
      |
      v
Predicted Keys
      |
      v
Cache Warming
```

Prediction history is persisted in PostgreSQL.

The current implementation uses an adaptive statistical heuristic rather than a trained machine-learning model.

## Testing

Run the unit and API tests:

```bash
pytest -q
```

Run syntax checks:

```bash
python -m py_compile main.py cache/predictive_warmer.py
```

The current development test suite has passed **20 tests**.

Distributed failover and replica recovery have also been manually exercised using the Docker environment.

## Configuration

Important Docker configuration includes:

- `FLASHCACHE_NODE_URLS`: Comma-separated distributed node URLs.
- `DATABASE_URL`: PostgreSQL connection string.
- Node identifiers and node-specific state-file configuration.

Use `.env.example` as the starting point and inspect `docker-compose.yml` for the complete service configuration.

## Project Structure

```text
FlashCache/
|
|-- cache/
|   |-- engine.py
|   |-- network_distributed_cache.py
|   |-- predictive_warmer.py
|   |-- cache_warmer.py
|   |-- idle_eviction.py
|   |-- observability.py
|   |-- versioning.py
|   |-- security.py
|   |-- singleflight.py
|   |-- circuit_breaker.py
|   |-- persistence.py
|   |-- negative_cache.py
|   |-- tracing.py
|
|-- benchmarks/
|-- data/
|-- test_data/
|
|-- database.py
|-- models.py
|-- main.py
|-- node_server.py
|-- metrics.py
|-- docker-compose.yml
|-- Dockerfile
|-- requirements.txt
|-- .env.example
|-- .gitignore
|-- README.md
```

## Current Development Status

Implemented and tested:

- Core caching and eviction policies.
- PostgreSQL integration.
- Cache-aside API.
- Distributed cache nodes.
- Replica recovery.
- Predictive warming.
- API authentication and tenant scoping.
- Monitoring and tracing.

Further development:

- Public hosted deployment.
- Developer SDK and packaging.
- Reproducible performance benchmarks.
- Interactive management dashboard.
- Expanded integration and load testing.

## Contributing

Contributions, bug reports and suggestions are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Implement and test your changes.
4. Submit a pull request with a clear description.

## License

See the repository's license file for applicable usage and distribution terms.