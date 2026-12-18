-- =====================================================================
-- PayLink  |  V2__topup_requests.sql
-- Adds topup_requests (audit/record of wallet top-ups).
-- Full card numbers are NEVER stored; only card_last4 (4 digits).
-- Depends on: V1__init.sql (set_updated_at function).
-- =====================================================================

CREATE TABLE topup_requests (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    wallet_id        BIGINT        NOT NULL,
    customer_id      BIGINT        NOT NULL,
    method           TEXT          NOT NULL,
    amount           NUMERIC(19,2) NOT NULL,
    card_last4       TEXT,
    agent_id         BIGINT,
    status           TEXT          NOT NULL DEFAULT 'pending',
    ledger_entry_id  BIGINT,
    failure_reason   TEXT,
    created_at       TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ   NOT NULL DEFAULT now(),

    CONSTRAINT fk_topup_wallet
        FOREIGN KEY (wallet_id) REFERENCES wallets(id) ON DELETE RESTRICT,
    CONSTRAINT fk_topup_customer
        FOREIGN KEY (customer_id) REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT fk_topup_agent
        FOREIGN KEY (agent_id) REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT fk_topup_ledger_entry
        FOREIGN KEY (ledger_entry_id) REFERENCES ledger_entries(id) ON DELETE RESTRICT,
    CONSTRAINT uq_topup_ledger_entry UNIQUE (ledger_entry_id),

    CONSTRAINT ck_topup_method
        CHECK (method IN ('card', 'agent_cash')),
    CONSTRAINT ck_topup_amount
        CHECK (amount > 0),
    CONSTRAINT ck_topup_status
        CHECK (status IN ('pending', 'success', 'failed')),
    CONSTRAINT ck_topup_card_last4
        CHECK (card_last4 IS NULL OR card_last4 ~ '^[0-9]{4}$'),
    CONSTRAINT ck_topup_agent_differs
        CHECK (agent_id IS NULL OR agent_id <> customer_id),
    CONSTRAINT ck_topup_method_fields CHECK (
           (method = 'card'       AND card_last4 IS NOT NULL AND agent_id IS NULL)
        OR (method = 'agent_cash' AND card_last4 IS NULL     AND agent_id IS NOT NULL)
    ),
    CONSTRAINT ck_topup_status_consistency CHECK (
           (status = 'success'                     AND ledger_entry_id IS NOT NULL)
        OR (status IN ('pending', 'failed')        AND ledger_entry_id IS NULL)
    )
);

CREATE INDEX ix_topup_wallet_created ON topup_requests (wallet_id, created_at);
CREATE INDEX ix_topup_status         ON topup_requests (status);
CREATE INDEX ix_topup_customer       ON topup_requests (customer_id, created_at);
CREATE INDEX ix_topup_agent          ON topup_requests (agent_id, created_at)
    WHERE agent_id IS NOT NULL;

CREATE TRIGGER trg_topup_requests_updated_at
    BEFORE UPDATE ON topup_requests
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();
