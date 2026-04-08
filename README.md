# Data Catalog

POC for a schema tracking service — maps services to business domains, snapshots DB table/column state over time, and attaches semantic embeddings for discovery.

---

## Concept

Services report their database schemas via a message queue. The catalog ingests them, tracks column drift (`old_columns` vs `current_columns`), and organizes everything under a domain → service → db_schema → db_table hierarchy. Domains and services are embedded with `all-MiniLM-L6-v2` (384-dim, pgvector) to enable semantic search on top of the catalog.

---

## Data Model

```
domain_product      id, name, description, embeddings vector(384), created_at, updated_at
service             id, name, domain_id FK, description, embeddings vector(384), created_at, updated_at
db_schemas          id, instance_name, domain, service_id FK, created_at, updated_at
db_tables           id, db_schemas_id FK, table, old_columns jsonb, current_columns jsonb, ingest_at, updated_at
```

---

## Stack

| | |
|---|---|
| Web | Django 4.2 + SQLAlchemy 2.0 (catalog models) |
| DB | PostgreSQL 16 + pgvector |
| Queue | django-q2 (ORM broker, same PG instance) |
| Embeddings | `sentence-transformers` — `all-MiniLM-L6-v2`, (for simplicity)
| Messaging | PostgreSQL-backed queue (pure Python, no broker service) |

Django ORM is used only for django-q2 internals. All catalog models go through SQLAlchemy.

---

## Running

```bash
cp .env.example .env  # adjust if needed
```

`.env` defaults:

```env
DJANGO_SECRET_KEY=change-me
DEBUG=True
POSTGRES_DB=data_catalog
POSTGRES_USER=catalog
POSTGRES_PASSWORD=catalog_pass
POSTGRES_HOST=db
POSTGRES_PORT=5432
DATABASE_URL=postgresql://catalog:catalog_pass@db:5432/data_catalog
```

**Docker**

```bash
docker compose up --build
```

**Podman**

```bash
podman compose up --build
```

> Requires `podman-compose` (`pip install podman-compose`). Alternatively, if you have Podman 4.7+ with the Docker-compatible socket enabled:
> ```bash
> systemctl --user start podman.socket   # Linux
> # or launch Podman Desktop on macOS
> DOCKER_HOST=unix://$XDG_RUNTIME_DIR/podman/podman.sock docker compose up --build
> ```

On startup `web` runs `manage.py migrate`, then `AppConfig.ready()` creates the `vector` extension and calls `Base.metadata.create_all()` for all SQLAlchemy tables.

---

## API

```
GET  /api/catalog/health/

POST /api/catalog/domains/
GET  /api/catalog/domains/all/
GET  /api/catalog/domains/search/?q=<text>&limit=10

POST /api/catalog/services/
GET  /api/catalog/services/all/
GET  /api/catalog/services/search/?q=<text>&limit=10
```

**Create domain**

```bash
curl -X POST http://localhost:8000/api/catalog/domains/ \
  -H "Content-Type: application/json" \
  -d '{"name": "Scheduling", "description": "Team shift planning"}'
```

**Create service**

```bash
curl -X POST http://localhost:8000/api/catalog/services/ \
  -H "Content-Type: application/json" \
  -d '{"name": "team-scheduling", "domain_id": 1, "description": "Manages shifts and positions"}'
```

**List all**

```bash
curl http://localhost:8000/api/catalog/domains/all/
curl http://localhost:8000/api/catalog/services/all/
```

**Semantic search**

```bash
curl "http://localhost:8000/api/catalog/domains/search/?q=shift+planning&limit=5"
curl "http://localhost:8000/api/catalog/services/search/?q=employee+scheduling"
```

Search embeds the query with the same `all-MiniLM-L6-v2` model and returns rows ordered by cosine distance.

---

## Schema Ingestion via Queue

Schema snapshots are pushed through a PostgreSQL-backed queue. The flow:

1. Edit `data/messages.json` with one or more ingestion payloads
2. `docker compose run sender` — reads the file, pushes each message into the queue
3. `processor` (always running) dequeues and processes each message

**Message format**

```json
{
  "service": "<service name>",
  "domain": "<domain name>",
  "instance_name": "<db instance, e.g. rds-1>",
  "tables": [
    {
      "name": "<table name>",
      "schema": "<db schema name>",
      "columns": [
        { "name": "<col>", "type": "<SQL type>", "pk": false, "nullable": true }
      ]
    }
  ]
}
```

**Example — `data/messages.json`**

```json
[
  {
    "service": "team-scheduling",
    "domain": "Scheduling",
    "instance_name": "rds-1",
    "tables": [
      {
        "name": "position",
        "schema": "team_scheduling",
        "columns": [
          { "name": "id",      "type": "INTEGER",      "pk": true,  "nullable": false },
          { "name": "code",    "type": "VARCHAR(64)",  "pk": false, "nullable": false },
          { "name": "name",    "type": "VARCHAR(120)", "pk": false, "nullable": false },
          { "name": "deleted", "type": "BOOLEAN",      "pk": false, "nullable": false },
          { "name": "created", "type": "TIMESTAMP",    "pk": false, "nullable": true  },
          { "name": "updated", "type": "TIMESTAMP",    "pk": false, "nullable": true  }
        ]
      },
      {
        "name": "shift",
        "schema": "team_scheduling",
        "columns": [
          { "name": "id",          "type": "INTEGER",   "pk": true,  "nullable": false },
          { "name": "position_id", "type": "INTEGER",   "pk": false, "nullable": false },
          { "name": "start_time",  "type": "TIMESTAMP", "pk": false, "nullable": false },
          { "name": "end_time",    "type": "TIMESTAMP", "pk": false, "nullable": false },
          { "name": "created",     "type": "TIMESTAMP", "pk": false, "nullable": true  }
        ]
      }
    ]
  }
]
```

**Trigger the sender manually** (while the stack is running):

```bash
docker compose run --rm sender   # Docker
podman compose run --rm sender   # Podman
```

The array in `messages.json` can hold multiple service payloads — all are enqueued in one run.
