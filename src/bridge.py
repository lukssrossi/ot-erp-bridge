"""Transactional Outbox worker syncing MES production lots to an ERP REST API."""

import json
import logging
import os
import random
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import httpx

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("ot-erp-bridge")

ERP_BASE_URL = os.getenv("ERP_BASE_URL", "http://localhost:8000")
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL_SECONDS", "3"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "5"))
DB_PATH = os.getenv("DB_PATH", "/data/outbox_demo.db")


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS erp_sync_outbox (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            idempotency_key TEXT NOT NULL UNIQUE,
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            retry_count INTEGER NOT NULL DEFAULT 0,
            next_attempt_utc TEXT NOT NULL,
            last_error TEXT
        )
        """
    )
    conn.commit()


def seed_demo_lot(conn: sqlite3.Connection, seq: int) -> None:
    lot_code = f"LOT-2026-{seq:04d}"
    key = f"{lot_code}:v1"
    payload = {
        "lot_code": lot_code,
        "work_order": f"WO-2026-{(seq % 10) + 100}",
        "machine_code": f"PRESS-0{(seq % 4) + 1}",
        "good_qty": random.randint(80, 220),
        "scrap_qty": random.randint(0, 4),
    }
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT OR IGNORE INTO erp_sync_outbox (idempotency_key, payload_json, next_attempt_utc)
        VALUES (?, ?, ?)
        """,
        (key, json.dumps(payload), now_iso),
    )
    conn.commit()


def backoff_seconds(retry_count: int) -> float:
    base = min(60.0, float(2**retry_count))
    return base + random.uniform(0.1, 0.8)


def process_pending(conn: sqlite3.Connection, client: httpx.Client) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    rows = conn.execute(
        """
        SELECT id, idempotency_key, payload_json, retry_count
        FROM erp_sync_outbox
        WHERE status = 'PENDING' AND next_attempt_utc <= ?
        ORDER BY id ASC LIMIT 10
        """,
        (now_iso,),
    ).fetchall()

    for row_id, key, payload_json, retries in rows:
        try:
            resp = client.post(
                f"{ERP_BASE_URL}/api/v1/lots",
                json=json.loads(payload_json),
                headers={"Idempotency-Key": key},
                timeout=5.0,
            )
            if resp.status_code in (200, 201, 409):
                conn.execute(
                    "UPDATE erp_sync_outbox SET status = 'SYNCED', last_error = NULL WHERE id = ?",
                    (row_id,),
                )
                logger.info("Synced %s (HTTP %d)", key, resp.status_code)
            else:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
        except Exception as exc:
            next_retries = retries + 1
            if next_retries >= MAX_RETRIES:
                conn.execute(
                    "UPDATE erp_sync_outbox SET status = 'DEAD_LETTER', retry_count = ?, last_error = ? WHERE id = ?",
                    (next_retries, str(exc)[:300], row_id),
                )
                logger.error("Dead-lettered %s after %d attempts: %s", key, next_retries, exc)
            else:
                delay = backoff_seconds(next_retries)
                next_ts = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()
                conn.execute(
                    "UPDATE erp_sync_outbox SET retry_count = ?, next_attempt_utc = ?, last_error = ? WHERE id = ?",
                    (next_retries, next_ts, str(exc)[:300], row_id),
                )
                logger.warning("Retry %d scheduled in %.1fs for %s (%s)", next_retries, delay, key, exc)
        conn.commit()


def main() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    seq = 1
    logger.info("OT-to-ERP Outbox Bridge started (target=%s)", ERP_BASE_URL)
    with httpx.Client() as client:
        while True:
            seed_demo_lot(conn, seq)
            seq += 1
            process_pending(conn, client)
            time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
