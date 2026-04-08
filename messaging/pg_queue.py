"""
PostgreSQL-backed queue using SKIP LOCKED.
All write operations are left uncommitted — callers own the transaction boundary.
"""
import os

import psycopg2
import psycopg2.extras

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://catalog:catalog_pass@db:5432/data_catalog",
)

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS message_queue (
    id          BIGSERIAL    PRIMARY KEY,
    payload     JSONB        NOT NULL,
    status      VARCHAR(20)  NOT NULL DEFAULT 'pending',
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_message_queue_pending
    ON message_queue (created_at)
    WHERE status = 'pending';
"""


def get_conn():
    conn = psycopg2.connect(DSN)
    conn.autocommit = False
    return conn


def ensure_table():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(_CREATE_TABLE)
        conn.commit()
    finally:
        conn.close()


def reset_stuck(conn):
    """On processor startup, return any 'processing' rows to 'pending'.
    Handles the case where the processor crashed mid-flight."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE message_queue SET status = 'pending' WHERE status = 'processing'"
        )


def enqueue(conn, message: dict):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO message_queue (payload) VALUES (%s)",
            (psycopg2.extras.Json(message),),
        )


def dequeue(conn):
    """Claim one pending message atomically.
    Returns (id, payload) or None if the queue is empty.
    Caller must commit() after ack() or rollback() on failure."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, payload
            FROM   message_queue
            WHERE  status = 'pending'
            ORDER  BY created_at
            FOR UPDATE SKIP LOCKED
            LIMIT  1
            """
        )
        row = cur.fetchone()
        if row is None:
            return None
        msg_id, payload = row
        cur.execute(
            "UPDATE message_queue SET status = 'processing' WHERE id = %s",
            (msg_id,),
        )
        return msg_id, payload


def ack(conn, msg_id: int):
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE message_queue SET status = 'done' WHERE id = %s",
            (msg_id,),
        )
