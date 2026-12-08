-- Microsoft SQL Server Schema: Modular MES Lot Traceability & Transactional ERP Outbox

CREATE TABLE dbo.WorkOrders (
    WorkOrderId      INT IDENTITY(1,1) PRIMARY KEY,
    WorkOrderCode    NVARCHAR(40)  NOT NULL UNIQUE,
    ProductSku       NVARCHAR(60)  NOT NULL,
    TargetQty        INT           NOT NULL,
    Status           NVARCHAR(20)  NOT NULL DEFAULT 'PLANNED',
    CreatedAtUtc     DATETIME2(3)  NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE dbo.ProductionLots (
    LotId            BIGINT IDENTITY(1,1) PRIMARY KEY,
    LotCode          NVARCHAR(50)  NOT NULL UNIQUE,
    WorkOrderId      INT           NOT NULL REFERENCES dbo.WorkOrders(WorkOrderId),
    MachineCode      NVARCHAR(30)  NOT NULL,
    GoodQty          INT           NOT NULL,
    ScrapQty         INT           NOT NULL DEFAULT 0,
    OperatorRole     NVARCHAR(30)  NOT NULL,
    OperatorUser     NVARCHAR(60)  NOT NULL,
    ProducedAtUtc    DATETIME2(3)  NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE dbo.MachineTelemetryEvents (
    EventId          BIGINT IDENTITY(1,1) PRIMARY KEY,
    MachineCode      NVARCHAR(30)  NOT NULL,
    LotId            BIGINT        NULL REFERENCES dbo.ProductionLots(LotId),
    Protocol         NVARCHAR(20)  NOT NULL, -- OPC-UA | MODBUS | RS485 | UDP
    State            NVARCHAR(20)  NOT NULL,
    CycleRatePerMin  DECIMAL(8,2)  NULL,
    RecordedAtUtc    DATETIME2(3)  NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE dbo.ErpSyncOutbox (
    OutboxId         BIGINT IDENTITY(1,1) PRIMARY KEY,
    IdempotencyKey   NVARCHAR(80)  NOT NULL UNIQUE,
    AggregateType    NVARCHAR(30)  NOT NULL,
    AggregateId      BIGINT        NOT NULL,
    PayloadJson      NVARCHAR(MAX) NOT NULL,
    Status           NVARCHAR(20)  NOT NULL DEFAULT 'PENDING', -- PENDING | SYNCED | DEAD_LETTER
    RetryCount       INT           NOT NULL DEFAULT 0,
    NextAttemptUtc   DATETIME2(3)  NOT NULL DEFAULT SYSUTCDATETIME(),
    LastError        NVARCHAR(400) NULL,
    SyncedAtUtc      DATETIME2(3)  NULL,
    CreatedAtUtc     DATETIME2(3)  NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE dbo.AuditLog (
    AuditId          BIGINT IDENTITY(1,1) PRIMARY KEY,
    ActorUser        NVARCHAR(60)  NOT NULL,
    ActorRole        NVARCHAR(30)  NOT NULL,
    ActionName       NVARCHAR(60)  NOT NULL,
    TargetEntity     NVARCHAR(60)  NOT NULL,
    DetailsJson      NVARCHAR(MAX) NULL,
    OccurredAtUtc    DATETIME2(3)  NOT NULL DEFAULT SYSUTCDATETIME()
);

-- Targeted covering indexes for worker polling & traceability lookups
CREATE INDEX IX_ErpSyncOutbox_Status_NextAttempt
    ON dbo.ErpSyncOutbox (Status, NextAttemptUtc)
    INCLUDE (IdempotencyKey, PayloadJson, RetryCount);

CREATE INDEX IX_ProductionLots_WorkOrder_LotCode
    ON dbo.ProductionLots (WorkOrderId, LotCode)
    INCLUDE (GoodQty, ScrapQty, ProducedAtUtc);

CREATE INDEX IX_MachineTelemetryEvents_Machine_Time
    ON dbo.MachineTelemetryEvents (MachineCode, RecordedAtUtc DESC);
