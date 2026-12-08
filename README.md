# OT-to-ERP Integration Bridge (`ot-erp-bridge`)

A modular, fault-tolerant **OT-to-ERP integration bridge** demonstrating industrial **production lot traceability** in **Microsoft SQL Server** paired with a **Transactional Outbox** worker that synchronizes plant events to an enterprise ERP REST API using **Idempotency-Key** headers and **exponential backoff**.

---

## Sequence Architecture (Transactional Outbox + Idempotent Sync)

```mermaid
sequenceDiagram
    participant ShopFloor as Shop Floor / Edge (Node-RED)
    participant SQL as SQL Server (MES + ErpSyncOutbox)
    participant Bridge as ot-erp-bridge Worker (Python)
    participant ERP as Enterprise ERP REST API

    ShopFloor->>SQL: INSERT ProductionLots + ErpSyncOutbox (Single Transaction)
    Bridge->>SQL: Poll PENDING outbox rows (ordered by CreatedAtUtc)
    Bridge->>ERP: POST /api/v1/lots (Header: Idempotency-Key)
    alt 200 OK or 409 Already Processed
        ERP-->>Bridge: Confirmed
        Bridge->>SQL: Mark SYNCED + Write AuditLog
    else 503 / Timeout (Transient Failure)
        ERP-->>Bridge: Error
        Bridge->>SQL: Increment RetryCount + Schedule NextAttemptUtc (Exponential Backoff)
    end
```

---

## Key Engineering Decisions

- **Transactional Outbox Pattern:** Guarantees plant production logs and ERP sync events are committed atomically—zero lost lot records if the ERP is undergoing maintenance or network connectivity drops.
- **Idempotent REST Delivery:** Every sync payload carries a deterministic `Idempotency-Key` (`lot_code + event_version`) so retries never double-count finished goods in the ERP.
- **Normalized SQL Server Schema (`sql/schema.sql`):** Separates `WorkOrders`, `ProductionLots`, `MachineTelemetryEvents`, `ErpSyncOutbox`, and `AuditLog` with targeted composite covering indexes (`IX_ErpSyncOutbox_Status_NextAttempt`, `IX_ProductionLots_WorkOrder_LotCode`) and RBAC operator attribution.

---

## Quickstart (Standalone Demo Mode)

Spins up the FastAPI mock ERP (simulating transient `503` failures and `409` duplicate protection) alongside the outbox bridge worker:

```bash
git clone https://github.com/lukssrossi/ot-erp-bridge.git
cd ot-erp-bridge
docker compose up -d --build
docker compose logs -f ot-erp-bridge
```

---

## Author

**Lucas Rossi González** — Industrial Automation & IIoT Engineer (OT/IT)  
[LinkedIn](https://www.linkedin.com/in/lucasrossigonzalez/) · [Live SCADA Demo](https://lukssrossi.github.io/scada-industrial-demo/)
