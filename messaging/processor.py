"""
processor.py — polls the PostgreSQL queue and ingests schema snapshots into the catalog.

Payload shape:
{
    "service":       "<name>",
    "domain":        "<name>",
    "instance_name": "<rds-1>",
    "tables": [
        {
            "name":    "<table>",
            "schema":  "<db schema>",
            "columns": [{"name": ..., "type": ..., "pk": ..., "nullable": ...}]
        }
    ]
}
"""
import json
import os
import time

import psycopg2.extras
from pgvector.psycopg2 import register_vector
from sentence_transformers import SentenceTransformer

from pg_queue import ack, dequeue, ensure_table, get_conn, reset_stuck

POLL_INTERVAL = int(os.environ.get("POLL_INTERVAL", "2"))

_model = None


def _embed(text: str) -> list:
    global _model
    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model.encode(text).tolist()


def _ingest(conn, payload: dict):
    domain_name          = payload["domain"]
    domain_description   = payload.get("domain_description") or None
    service_name         = payload["service"]
    service_description  = payload.get("service_description") or None
    instance_name        = payload["instance_name"]
    tables               = payload.get("tables", [])

    with conn.cursor() as cur:
        # 1. upsert domain_product
        cur.execute(
            """
            INSERT INTO domain_product (name, description)
            VALUES (%s, %s)
            ON CONFLICT (name) DO UPDATE
                SET description = COALESCE(EXCLUDED.description, domain_product.description)
            RETURNING id
            """,
            (domain_name, domain_description),
        )
        domain_id = cur.fetchone()[0]

        # 2. upsert service
        embedding = _embed(f"{service_name} {service_description or domain_name}")
        cur.execute(
            """
            INSERT INTO service (name, domain_id, description, embeddings)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (name, domain_id) DO UPDATE
                SET description = COALESCE(EXCLUDED.description, service.description),
                    embeddings  = EXCLUDED.embeddings
            RETURNING id
            """,
            (service_name, domain_id, service_description, embedding),
        )
        service_id = cur.fetchone()[0]

        # 3. upsert db_schemas
        cur.execute(
            """
            INSERT INTO db_schemas (instance_name, domain, service_id)
            VALUES (%s, %s, %s)
            ON CONFLICT (instance_name, service_id) DO UPDATE SET domain = EXCLUDED.domain
            RETURNING id
            """,
            (instance_name, domain_name, service_id),
        )
        schema_id = cur.fetchone()[0]

        # 4. upsert db_tables — track column drift
        for table in tables:
            columns = psycopg2.extras.Json(table["columns"])
            cur.execute(
                """
                INSERT INTO db_tables (db_schemas_id, "table", current_columns, ingest_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (db_schemas_id, "table") DO UPDATE
                    SET old_columns     = db_tables.current_columns,
                        current_columns = EXCLUDED.current_columns,
                        ingest_at       = NOW(),
                        updated_at      = NOW()
                """,
                (schema_id, table["name"], columns),
            )


def main():
    ensure_table()

    conn = get_conn()
    register_vector(conn)

    try:
        reset_stuck(conn)
        conn.commit()

        print("[processor] waiting for messages ...")

        while True:
            result = dequeue(conn)
            if result is None:
                conn.commit()
                time.sleep(POLL_INTERVAL)
                continue

            msg_id, payload = result
            try:
                _ingest(conn, payload)
                ack(conn, msg_id)
                conn.commit()
                print(f"[processor] ingested -> service={payload.get('service')!r} "
                      f"tables={[t['name'] for t in payload.get('tables', [])]}")
            except Exception as exc:
                conn.rollback()
                print(f"[processor] ERROR on msg {msg_id}: {exc}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
