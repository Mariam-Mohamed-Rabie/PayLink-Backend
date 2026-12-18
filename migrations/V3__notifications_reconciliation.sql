
-- =====================================================================
-- PayLink | V3__notifications_reconciliation.sql
-- Notifications, payment events, and settlement reconciliation.
-- Depends on V1__init.sql (users, set_updated_at).
-- Payment records belong to another module, so payment_ref has no FK.
-- =====================================================================

-- 1. Notifications
CREATE TABLE notifications (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id     BIGINT NOT NULL,
    payment_ref     UUID,
    channel         TEXT NOT NULL,
    recipient       TEXT NOT NULL,
    message         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    attempts        INTEGER NOT NULL DEFAULT 0,
    max_attempts    INTEGER NOT NULL DEFAULT 4,
    next_retry_at   TIMESTAMPTZ,
    last_error      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_notifications_customer
        FOREIGN KEY (customer_id) REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT ck_notifications_channel
        CHECK (channel IN ('email', 'sms', 'push')),
    CONSTRAINT ck_notifications_status
        CHECK (status IN ('pending', 'sent', 'undelivered')),
    CONSTRAINT ck_notifications_attempts
        CHECK (attempts >= 0 AND max_attempts > 0 AND attempts <= max_attempts)
);

CREATE INDEX ix_notifications_customer
    ON notifications (customer_id, created_at);
CREATE INDEX ix_notifications_status_retry
    ON notifications (status, next_retry_at);

CREATE TRIGGER trg_notifications_updated_at
    BEFORE UPDATE ON notifications
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();


-- 2. Notification attempts
CREATE TABLE notification_attempts (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    notification_id     BIGINT NOT NULL,
    attempt_number      INTEGER NOT NULL,
    success             BOOLEAN NOT NULL,
    provider_response   TEXT,
    error_message       TEXT,
    attempted_at        TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_attempts_notification
        FOREIGN KEY (notification_id)
        REFERENCES notifications(id) ON DELETE RESTRICT,
    CONSTRAINT ck_attempt_number CHECK (attempt_number > 0),
    CONSTRAINT uq_notification_attempt
        UNIQUE (notification_id, attempt_number)
);

CREATE INDEX ix_notification_attempts_notification
    ON notification_attempts (notification_id, attempted_at);


-- 3. Payment events (event_id matches the application event contract)
CREATE TABLE payment_events (
    event_id       TEXT PRIMARY KEY,
    payment_ref    UUID NOT NULL,
    customer_id    BIGINT NOT NULL,
    amount         NUMERIC(19,2) NOT NULL,
    status         TEXT NOT NULL,
    event_type     TEXT NOT NULL DEFAULT 'payment.updated',
    payload        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at   TIMESTAMPTZ,

    CONSTRAINT fk_payment_events_customer
        FOREIGN KEY (customer_id) REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT ck_payment_events_amount CHECK (amount > 0)
);

CREATE INDEX ix_payment_events_payment_ref
    ON payment_events (payment_ref);
CREATE INDEX ix_payment_events_created
    ON payment_events (created_at);


-- 4. Settlement files
CREATE TABLE settlement_files (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    file_name       TEXT NOT NULL,
    checksum        TEXT,
    status          TEXT NOT NULL DEFAULT 'uploaded',
    record_count    INTEGER NOT NULL DEFAULT 0,
    uploaded_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at    TIMESTAMPTZ,

    CONSTRAINT ck_settlement_file_status
        CHECK (status IN ('uploaded', 'processing', 'completed', 'failed')),
    CONSTRAINT ck_settlement_record_count CHECK (record_count >= 0),
    CONSTRAINT ck_settlement_checksum
        CHECK (checksum IS NULL OR checksum ~ '^[0-9a-fA-F]{64}$')
);

CREATE UNIQUE INDEX uq_settlement_file_checksum
    ON settlement_files (checksum)
    WHERE checksum IS NOT NULL;


-- 5. Reconciliation results
CREATE TABLE reconciliation_results (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    settlement_file_id  BIGINT NOT NULL,
    payment_ref         UUID NOT NULL,
    expected_amount     NUMERIC(19,2),
    settlement_amount   NUMERIC(19,2),
    status              TEXT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_reconciliation_file
        FOREIGN KEY (settlement_file_id)
        REFERENCES settlement_files(id) ON DELETE RESTRICT,
    CONSTRAINT ck_reconciliation_status
        CHECK (status IN (
            'matched',
            'amount_mismatch',
            'missing_from_settlement',
            'unknown_payment',
            'failed_payment_in_settlement',
            'unknown_payment_settled',
            'unknown_payment_missing'
        )),
    CONSTRAINT ck_reconciliation_expected_amount
        CHECK (expected_amount IS NULL OR expected_amount > 0),
    CONSTRAINT ck_reconciliation_settlement_amount
        CHECK (settlement_amount IS NULL OR settlement_amount > 0),
    CONSTRAINT ck_reconciliation_amount_presence CHECK (
           (status = 'matched'
                AND expected_amount IS NOT NULL
                AND settlement_amount IS NOT NULL)
        OR (status = 'amount_mismatch'
                AND expected_amount IS NOT NULL
                AND settlement_amount IS NOT NULL)
        OR (status = 'missing_from_settlement'
                AND expected_amount IS NOT NULL
                AND settlement_amount IS NULL)
        OR (status = 'unknown_payment'
                AND expected_amount IS NULL
                AND settlement_amount IS NOT NULL)
    ),
    CONSTRAINT uq_reconciliation_file_payment
        UNIQUE (settlement_file_id, payment_ref)
);

CREATE INDEX ix_reconciliation_status
    ON reconciliation_results (status);
CREATE INDEX ix_reconciliation_payment_ref
    ON reconciliation_results (payment_ref);

