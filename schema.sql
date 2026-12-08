-- Wiremit transfers service: database schema (PostgreSQL 16)
-- Running this file again starts from a clean database.

DROP TABLE IF EXISTS transfers;
DROP TABLE IF EXISTS recipients;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name   TEXT        NOT NULL CHECK (length(trim(full_name)) > 0),
    email       TEXT        NOT NULL UNIQUE,
    phone       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE recipients (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id  BIGINT      NOT NULL REFERENCES customers (id) ON DELETE CASCADE,
    full_name    TEXT        NOT NULL CHECK (length(trim(full_name)) > 0),
    phone        TEXT,
    country      CHAR(2)     NOT NULL DEFAULT 'ZW',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- lets transfers check that a recipient belongs to the sending customer (see below)
    UNIQUE (id, customer_id)
);

CREATE TABLE transfers (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id   BIGINT         NOT NULL REFERENCES customers (id),
    recipient_id  BIGINT         NOT NULL,
    -- money is stored as exact decimals (never floats), in USD with 2 decimal places
    amount        NUMERIC(12, 2) NOT NULL CHECK (amount BETWEEN 10 AND 1000),
    fee           NUMERIC(12, 2) NOT NULL CHECK (fee >= 2),
    total         NUMERIC(12, 2) NOT NULL,
    status        TEXT           NOT NULL DEFAULT 'PENDING'
                  CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'CANCELLED')),
    created_at    TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ    NOT NULL DEFAULT now(),
    -- optional key sent by the client; a retry with the same key returns the first transfer
    idempotency_key TEXT CHECK (length(idempotency_key) BETWEEN 1 AND 100),
    CONSTRAINT total_is_amount_plus_fee CHECK (total = amount + fee),
    -- one transfer per key per customer, so a retried request can never send money twice
    CONSTRAINT one_transfer_per_idempotency_key UNIQUE (customer_id, idempotency_key),
    -- the recipient must belong to the same customer: the database itself enforces it
    CONSTRAINT recipient_belongs_to_customer
        FOREIGN KEY (recipient_id, customer_id) REFERENCES recipients (id, customer_id)
);

-- "A customer's transfers, newest first" and the monthly totals per customer
CREATE INDEX transfers_customer_created_idx ON transfers (customer_id, created_at DESC);
-- "PENDING transfers older than 1 hour": only pending rows are indexed, so it stays small
CREATE INDEX transfers_pending_created_idx ON transfers (created_at) WHERE status = 'PENDING';
CREATE INDEX recipients_customer_idx ON recipients (customer_id);
