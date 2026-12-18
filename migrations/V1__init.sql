-- =====================================================================
-- PayLink  |  V1__init.sql  |  Accounts, Wallet, Biller Catalog, Refund, Config
-- PostgreSQL 15+
-- Money: NUMERIC(19,2) everywhere. Wallet balance is NEVER a column:
-- it is derived from ledger_entries (see view v_wallet_balances).
-- Financial tables: ON DELETE RESTRICT only. No CASCADE anywhere.
-- =====================================================================


-- ---------------------------------------------------------------------
-- 0. Shared trigger functions
-- ---------------------------------------------------------------------

-- Blocks UPDATE / DELETE / TRUNCATE on append-only tables.
CREATE FUNCTION forbid_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% on % is not allowed: table is append-only',
        TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation';
END;
$$;


-- Sets NEW.updated_at = now() on UPDATE. Applied to tables that have
-- updated_at. Uses WHEN (OLD.* IS DISTINCT FROM NEW.*) to skip no-op updates.
CREATE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;


-- ---------------------------------------------------------------------
-- 1. Accounts
-- ---------------------------------------------------------------------

CREATE TABLE users (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    phone          TEXT        NOT NULL,
    full_name      TEXT        NOT NULL,
    email          TEXT,
    password_hash  TEXT        NOT NULL,
    role           TEXT        NOT NULL,
    is_active      BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_users_phone      UNIQUE (phone),
    CONSTRAINT uq_users_id_role    UNIQUE (id, role),   -- target for composite FK below
    CONSTRAINT ck_users_phone_e164 CHECK (phone ~ '^\+[1-9][0-9]{7,14}$'),
    CONSTRAINT ck_users_role       CHECK (role IN ('customer', 'agent', 'support', 'admin'))
);

CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();


-- Customer-only data. The composite FK + CHECK guarantee that only users
-- whose role is 'customer' can have a row here.
CREATE TABLE customer_profiles (
    user_id             BIGINT      PRIMARY KEY,
    role                TEXT        NOT NULL DEFAULT 'customer',
    verification_level  TEXT        NOT NULL DEFAULT 'basic',
    verified_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_customer_profiles_user
        FOREIGN KEY (user_id, role) REFERENCES users (id, role) ON DELETE RESTRICT,
    CONSTRAINT ck_customer_profiles_role  CHECK (role = 'customer'),
    CONSTRAINT ck_customer_profiles_level CHECK (verification_level IN ('basic', 'verified')),
    CONSTRAINT ck_customer_profiles_verified_at
        CHECK ((verification_level = 'verified') = (verified_at IS NOT NULL))
);

CREATE TRIGGER trg_customer_profiles_updated_at
    BEFORE UPDATE ON customer_profiles
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();


-- ---------------------------------------------------------------------
-- 2. Audit log (append-only). Created before the ledger because the
--    ledger has a trigger that writes into it.
-- ---------------------------------------------------------------------

CREATE TABLE audit_log (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_user_id  BIGINT,                         -- NULL = system / background job
    actor_role     TEXT,
    action         TEXT        NOT NULL,           -- e.g. 'ledger.hold', 'admin.biller.update'
    entity_type    TEXT        NOT NULL,           -- e.g. 'ledger_entry', 'biller', 'config'
    entity_id      TEXT        NOT NULL,
    details        JSONB       NOT NULL DEFAULT '{}'::jsonb,
    ip_address     INET,
    request_id     TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_audit_actor
        FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_audit_actor_role
        CHECK (actor_role IS NULL OR actor_role IN ('customer', 'agent', 'support', 'admin'))
);

CREATE INDEX ix_audit_entity        ON audit_log (entity_type, entity_id);
CREATE INDEX ix_audit_actor_created ON audit_log (actor_user_id, created_at);
CREATE INDEX ix_audit_created       ON audit_log (created_at);

CREATE TRIGGER trg_audit_log_no_mutation
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER trg_audit_log_no_truncate
    BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_mutation();


-- ---------------------------------------------------------------------
-- 3. Wallet + ledger
-- ---------------------------------------------------------------------

CREATE TABLE wallets (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     BIGINT      NOT NULL,
    currency    CHAR(3)     NOT NULL DEFAULT 'EGP',
    status      TEXT        NOT NULL DEFAULT 'active',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- NOTE: deliberately NO balance column. See v_wallet_balances.

    CONSTRAINT fk_wallets_user     FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT uq_wallets_user     UNIQUE (user_id),
    CONSTRAINT ck_wallets_currency CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_wallets_status   CHECK (status IN ('active', 'frozen', 'closed'))
);

CREATE TRIGGER trg_wallets_updated_at
    BEFORE UPDATE ON wallets
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();


CREATE TABLE ledger_entries (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,   -- authoritative order
    wallet_id      BIGINT        NOT NULL,
    bucket         TEXT          NOT NULL,
    signed_amount  NUMERIC(19,2) NOT NULL,
    entry_type     TEXT          NOT NULL,
    payment_ref    UUID,                          -- NULL allowed only for topup
    created_at     TIMESTAMPTZ   NOT NULL DEFAULT now(),

    CONSTRAINT fk_ledger_wallet
        FOREIGN KEY (wallet_id) REFERENCES wallets (id) ON DELETE RESTRICT,
    CONSTRAINT ck_ledger_bucket
        CHECK (bucket IN ('available', 'held')),
    CONSTRAINT ck_ledger_entry_type
        CHECK (entry_type IN ('topup', 'hold', 'release', 'charge', 'refund', 'commission')),
    CONSTRAINT ck_ledger_amount_nonzero
        CHECK (signed_amount <> 0),
    CONSTRAINT ck_ledger_payment_ref_required
        CHECK (entry_type = 'topup' OR payment_ref IS NOT NULL),

    -- Allowed (entry_type, bucket, sign) combinations:
    --   topup      available  +
    --   hold       available  -   and   held       +   (pair)
    --   release    held       -   and   available  +   (pair)
    --   charge     held       -
    --   refund     available  +
    --   commission available  +
    CONSTRAINT ck_ledger_sign_matrix CHECK (
           (entry_type = 'topup'      AND bucket = 'available' AND signed_amount > 0)
        OR (entry_type = 'hold'       AND ((bucket = 'available' AND signed_amount < 0)
                                        OR (bucket = 'held'      AND signed_amount > 0)))
        OR (entry_type = 'release'    AND ((bucket = 'held'      AND signed_amount < 0)
                                        OR (bucket = 'available' AND signed_amount > 0)))
        OR (entry_type = 'charge'     AND bucket = 'held'      AND signed_amount < 0)
        OR (entry_type = 'refund'     AND bucket = 'available' AND signed_amount > 0)
        OR (entry_type = 'commission' AND bucket = 'available' AND signed_amount > 0)
    ),

    -- Idempotency: each (wallet, payment, type, bucket) can be written once.
    -- 'bucket' is part of the key because hold/release legitimately have 2 rows.
    -- NULL payment_ref (topups) is treated as distinct by PostgreSQL, so this
    -- constraint does not de-duplicate topups.
    CONSTRAINT uq_ledger_idempotency
        UNIQUE (wallet_id, payment_ref, entry_type, bucket)
);

CREATE INDEX ix_ledger_wallet_created ON ledger_entries (wallet_id, created_at);
CREATE INDEX ix_ledger_payment_ref    ON ledger_entries (payment_ref);
-- Covering index so SUM(signed_amount) per wallet/bucket can be index-only.
CREATE INDEX ix_ledger_wallet_bucket  ON ledger_entries (wallet_id, bucket) INCLUDE (signed_amount);

-- Append-only: no UPDATE / DELETE / TRUNCATE ever. Corrections = new entries.
CREATE TRIGGER trg_ledger_no_mutation
    BEFORE UPDATE OR DELETE ON ledger_entries
    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER trg_ledger_no_truncate
    BEFORE TRUNCATE ON ledger_entries
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_mutation();

-- A hold / release must consist of exactly two entries that net to zero.
-- Checked at COMMIT (deferred) so both rows can be inserted in any order.
CREATE FUNCTION check_ledger_pair_balanced() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_count INT;
    v_sum   NUMERIC(19,2);
BEGIN
    SELECT count(*), COALESCE(sum(signed_amount), 0)
      INTO v_count, v_sum
      FROM ledger_entries
     WHERE wallet_id   = NEW.wallet_id
       AND payment_ref = NEW.payment_ref
       AND entry_type  = NEW.entry_type;

    IF v_count <> 2 OR v_sum <> 0 THEN
        RAISE EXCEPTION
            '% for payment_ref % must be exactly two entries netting to zero (found % entries, sum %)',
            NEW.entry_type, NEW.payment_ref, v_count, v_sum
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER ctrg_ledger_pair_balanced
    AFTER INSERT ON ledger_entries
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    WHEN (NEW.entry_type IN ('hold', 'release'))
    EXECUTE FUNCTION check_ledger_pair_balanced();

-- Audit row written automatically in the SAME transaction as every ledger
-- entry. The application sets the actor per transaction with:
--   SELECT set_config('app.actor_user_id', '<id>', true);
--   SELECT set_config('app.actor_role',    '<role>', true);
CREATE FUNCTION audit_ledger_insert() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO audit_log (actor_user_id, actor_role, action, entity_type, entity_id, details)
    VALUES (
        NULLIF(current_setting('app.actor_user_id', true), '')::BIGINT,
        NULLIF(current_setting('app.actor_role',    true), ''),
        'ledger.' || NEW.entry_type,
        'ledger_entry',
        NEW.id::TEXT,
        jsonb_build_object(
            'wallet_id',     NEW.wallet_id,
            'bucket',        NEW.bucket,
            'signed_amount', NEW.signed_amount,
            'payment_ref',   NEW.payment_ref
        )
    );
    RETURN NULL;
END;
$$;

CREATE TRIGGER trg_ledger_audit
    AFTER INSERT ON ledger_entries
    FOR EACH ROW EXECUTE FUNCTION audit_ledger_insert();

-- Derived balances (never stored).
CREATE VIEW v_wallet_balances AS
SELECT w.id AS wallet_id,
       COALESCE(SUM(le.signed_amount) FILTER (WHERE le.bucket = 'available'), 0)::NUMERIC(19,2) AS available_balance,
       COALESCE(SUM(le.signed_amount) FILTER (WHERE le.bucket = 'held'),      0)::NUMERIC(19,2) AS held_balance
  FROM wallets w
  LEFT JOIN ledger_entries le ON le.wallet_id = w.id
 GROUP BY w.id;


-- ---------------------------------------------------------------------
-- 4. Biller catalog
-- ---------------------------------------------------------------------

CREATE TABLE biller_categories (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        TEXT        NOT NULL,
    name        TEXT        NOT NULL,
    is_active   BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_biller_categories_code UNIQUE (code)
);

CREATE TABLE billers (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_id  BIGINT      NOT NULL,
    code         TEXT        NOT NULL,
    name         TEXT        NOT NULL,
    is_active    BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_billers_category
        FOREIGN KEY (category_id) REFERENCES biller_categories (id) ON DELETE RESTRICT,
    CONSTRAINT uq_billers_code UNIQUE (code)
);
CREATE INDEX ix_billers_category ON billers (category_id);

CREATE TRIGGER trg_billers_updated_at
    BEFORE UPDATE ON billers
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();

CREATE TABLE biller_services (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    biller_id   BIGINT        NOT NULL,
    code        TEXT          NOT NULL,
    name        TEXT          NOT NULL,
    min_amount  NUMERIC(19,2) NOT NULL,
    max_amount  NUMERIC(19,2) NOT NULL,
    is_active   BOOLEAN       NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ   NOT NULL DEFAULT now(),

    CONSTRAINT fk_biller_services_biller
        FOREIGN KEY (biller_id) REFERENCES billers (id) ON DELETE RESTRICT,
    CONSTRAINT uq_biller_services_code UNIQUE (biller_id, code),
    CONSTRAINT ck_biller_services_min  CHECK (min_amount > 0),
    CONSTRAINT ck_biller_services_max  CHECK (max_amount >= min_amount)
);
CREATE INDEX ix_biller_services_biller ON biller_services (biller_id);

CREATE TRIGGER trg_biller_services_updated_at
    BEFORE UPDATE ON biller_services
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();

CREATE TABLE biller_service_fields (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    service_id     BIGINT      NOT NULL,
    name           TEXT        NOT NULL,            -- machine key, e.g. 'meter_number'
    label          TEXT        NOT NULL,            -- display text
    field_type     TEXT        NOT NULL,
    is_required    BOOLEAN     NOT NULL DEFAULT TRUE,
    display_order  SMALLINT    NOT NULL DEFAULT 0,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_service_fields_service
        FOREIGN KEY (service_id) REFERENCES biller_services (id) ON DELETE RESTRICT,
    CONSTRAINT uq_service_fields_name UNIQUE (service_id, name),
    CONSTRAINT ck_service_fields_type
        CHECK (field_type IN ('text', 'number', 'phone', 'date'))
);
CREATE INDEX ix_service_fields_service ON biller_service_fields (service_id, display_order);


-- ---------------------------------------------------------------------
-- 5. Refund requests (separate from payments; payments are never modified)
-- ---------------------------------------------------------------------

CREATE TABLE refund_requests (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    payment_ref             UUID          NOT NULL,   -- payment lives in another module: no FK
    wallet_id               BIGINT        NOT NULL,   -- wallet that gets the refund credit
    requested_by            BIGINT        NOT NULL,
    amount                  NUMERIC(19,2) NOT NULL,   -- BILL amount only, never the fee
    reason                  TEXT          NOT NULL,
    status                  TEXT          NOT NULL DEFAULT 'pending',
    reviewed_by             BIGINT,
    reviewed_at             TIMESTAMPTZ,
    review_note             TEXT,
    refund_ledger_entry_id  BIGINT,                   -- set when the credit is posted
    created_at              TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ   NOT NULL DEFAULT now(),

    CONSTRAINT fk_refund_wallet
        FOREIGN KEY (wallet_id) REFERENCES wallets (id) ON DELETE RESTRICT,
    CONSTRAINT fk_refund_requested_by
        FOREIGN KEY (requested_by) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_refund_reviewed_by
        FOREIGN KEY (reviewed_by) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_refund_ledger_entry
        FOREIGN KEY (refund_ledger_entry_id) REFERENCES ledger_entries (id) ON DELETE RESTRICT,
    CONSTRAINT uq_refund_ledger_entry UNIQUE (refund_ledger_entry_id),

    CONSTRAINT ck_refund_amount CHECK (amount > 0),
    CONSTRAINT ck_refund_status
        CHECK (status IN ('pending', 'approved', 'rejected', 'processed')),
    CONSTRAINT ck_refund_reviewer_differs
        CHECK (reviewed_by IS NULL OR reviewed_by <> requested_by),
    CONSTRAINT ck_refund_state_consistency CHECK (
           (status = 'pending'
                AND reviewed_by IS NULL AND reviewed_at IS NULL
                AND refund_ledger_entry_id IS NULL)
        OR (status IN ('approved', 'rejected')
                AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL
                AND refund_ledger_entry_id IS NULL)
        OR (status = 'processed'
                AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL
                AND refund_ledger_entry_id IS NOT NULL)
    )
);

-- At most one live (pending / approved / processed) refund per payment.
-- A rejected request does not block a new one.
CREATE UNIQUE INDEX uq_refund_one_active_per_payment
    ON refund_requests (payment_ref)
    WHERE status IN ('pending', 'approved', 'processed');

CREATE INDEX ix_refund_payment_ref    ON refund_requests (payment_ref);
CREATE INDEX ix_refund_wallet_created ON refund_requests (wallet_id, created_at);
CREATE INDEX ix_refund_status_created ON refund_requests (status, created_at);

CREATE TRIGGER trg_refund_requests_updated_at
    BEFORE UPDATE ON refund_requests
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();


-- ---------------------------------------------------------------------
-- 6. Config
-- ---------------------------------------------------------------------

CREATE TABLE config (
    key          TEXT        PRIMARY KEY,
    value        JSONB       NOT NULL,
    description  TEXT,
    updated_by   BIGINT,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT fk_config_updated_by
        FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE TRIGGER trg_config_updated_at
    BEFORE UPDATE ON config
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
    EXECUTE FUNCTION set_updated_at();
