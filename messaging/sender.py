"""
sender.py — reads messages.json and pushes each message into the PostgreSQL queue.
"""
import json
import os
import sys
import time

from pg_queue import ensure_table, enqueue, get_conn

DATA_FILE = os.environ.get("DATA_FILE", "/data/messages.json")
DB_RETRIES = 10
DB_RETRY_DELAY = 3


def _wait_for_db():
    from pg_queue import get_conn
    for attempt in range(1, DB_RETRIES + 1):
        try:
            conn = get_conn()
            conn.close()
            return
        except Exception as exc:
            print(f"[sender] DB not ready (attempt {attempt}/{DB_RETRIES}): {exc}")
            time.sleep(DB_RETRY_DELAY)
    print("[sender] ERROR: could not connect to DB after retries")
    sys.exit(1)


def main():
    try:
        with open(DATA_FILE) as f:
            messages = json.load(f)
    except FileNotFoundError:
        print(f"[sender] ERROR: {DATA_FILE} not found")
        sys.exit(1)
    except json.JSONDecodeError as exc:
        print(f"[sender] ERROR: invalid JSON — {exc}")
        sys.exit(1)

    _wait_for_db()
    ensure_table()

    conn = get_conn()
    try:
        for msg in messages:
            enqueue(conn, msg)
            print(f"[sender] queued -> {msg}")
        conn.commit()
    finally:
        conn.close()

    print(f"[sender] done — {len(messages)} message(s) queued")


if __name__ == "__main__":
    main()
