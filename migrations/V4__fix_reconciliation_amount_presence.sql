ALTER TABLE reconciliation_results
DROP CONSTRAINT ck_reconciliation_amount_presence;

ALTER TABLE reconciliation_results
ADD CONSTRAINT ck_reconciliation_amount_presence CHECK (
    (
        status IN (
            'matched',
            'amount_mismatch',
            'failed_payment_in_settlement',
            'unknown_payment_settled'
        )
        AND expected_amount IS NOT NULL
        AND settlement_amount IS NOT NULL
    )
    OR (
        status IN (
            'missing_from_settlement',
            'unknown_payment_missing'
        )
        AND expected_amount IS NOT NULL
        AND settlement_amount IS NULL
    )
    OR (
        status = 'unknown_payment'
        AND expected_amount IS NULL
        AND settlement_amount IS NOT NULL
    )
);
