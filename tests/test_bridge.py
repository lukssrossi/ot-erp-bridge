import json
import sqlite3
from fastapi.testclient import TestClient

from src.bridge import backoff_seconds, init_db, seed_demo_lot
from src.mock_erp import app


def test_outbox_init_and_idempotent_seed(tmp_path):
    db_file = tmp_path / "test_outbox.db"
    conn = sqlite3.connect(db_file)
    init_db(conn)
    seed_demo_lot(conn, 1)
    seed_demo_lot(conn, 1)  # duplicate insert must be ignored
    rows = conn.execute("SELECT idempotency_key, payload_json, status FROM erp_sync_outbox").fetchall()
    assert len(rows) == 1
    assert rows[0][0] == "LOT-2026-0001:v1"
    assert json.loads(rows[0][1])["lot_code"] == "LOT-2026-0001"
    assert rows[0][2] == "PENDING"


def test_exponential_backoff_bounds():
    d1 = backoff_seconds(1)
    d3 = backoff_seconds(3)
    assert 2.0 <= d1 <= 3.0
    assert 8.0 <= d3 <= 9.0


def test_mock_erp_idempotency_conflict():
    client = TestClient(app)
    payload = {
        "lot_code": "LOT-TEST-01",
        "work_order": "WO-100",
        "machine_code": "PRESS-01",
        "good_qty": 120,
        "scrap_qty": 1,
    }
    headers = {"Idempotency-Key": "LOT-TEST-01:v1"}
    # Retry until accepted once (in case random 503 triggers)
    first_status = None
    for _ in range(10):
        resp = client.post("/api/v1/lots", json=payload, headers=headers)
        if resp.status_code == 200:
            first_status = 200
            break
    assert first_status == 200
    dup = client.post("/api/v1/lots", json=payload, headers=headers)
    assert dup.status_code == 409
