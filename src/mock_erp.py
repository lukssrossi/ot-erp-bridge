"""Mock Enterprise ERP REST receiver simulating idempotency and transient faults."""

import random
from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel

app = FastAPI(title="Mock Enterprise ERP API", version="1.0.0")
_PROCESSED_KEYS: set[str] = set()


class LotSyncPayload(BaseModel):
    lot_code: str
    work_order: str
    machine_code: str
    good_qty: int
    scrap_qty: int = 0


@app.post("/api/v1/lots")
def ingest_lot(
    payload: LotSyncPayload,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
) -> dict:
    if idempotency_key in _PROCESSED_KEYS:
        response.status_code = 409
        return {"status": "duplicate_ignored", "idempotency_key": idempotency_key}

    # Simulate occasional transient ERP outage (~20%) to exercise retry backoff
    if random.random() < 0.20:
        raise HTTPException(status_code=503, detail="ERP upstream temporarily busy")

    _PROCESSED_KEYS.add(idempotency_key)
    return {
        "status": "accepted",
        "lot_code": payload.lot_code,
        "idempotency_key": idempotency_key,
    }
