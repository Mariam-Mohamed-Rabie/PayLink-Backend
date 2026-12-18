"""CSV settlement reconciliation using payment reference, amount and status."""

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import StringIO
from uuid import UUID


@dataclass
class ReconciliationResult:
    payment_ref: UUID
    status: str
    expected_amount: Decimal | None
    settlement_amount: Decimal | None


def parse_amount(value: str, field_name: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid {field_name}: {value}")

    if not amount.is_finite() or amount <= 0:
        raise ValueError(f"{field_name} must be a positive amount")

    return amount


def reconcile(payments: list[dict], csv_content: str) -> list[ReconciliationResult]:
    reader = csv.DictReader(StringIO(csv_content))

    if not reader.fieldnames or not {"payment_ref", "amount"}.issubset(reader.fieldnames):
        raise ValueError("CSV must contain payment_ref and amount columns")

    settlements = {}

    for row_number, row in enumerate(reader, start=2):
        ref = (row.get("payment_ref") or "").strip()

        if not ref:
            raise ValueError(f"Missing payment_ref at CSV row {row_number}")

        try:
            ref = UUID(ref)
        except ValueError:
            raise ValueError(f"Invalid payment_ref at CSV row {row_number}")

        if ref in settlements:
            raise ValueError(f"Duplicate settlement payment_ref: {ref}")

        settlements[ref] = parse_amount(row.get("amount"), "settlement amount")

    payment_map = {}

    for payment in payments:
        ref = payment.get("payment_ref")
        if not isinstance(ref, UUID):
            raise ValueError("Payment reference must be a UUID")

        if ref in payment_map:
            raise ValueError(f"Duplicate payment reference: {ref}")

        amount = parse_amount(payment.get("amount"), "payment amount")
        status = str(payment.get("status", "Completed")).strip().lower()

        if status not in {"completed", "failed", "unknown"}:
            raise ValueError(f"Unsupported payment status: {status}")

        payment_map[ref] = (amount, status)

    results = []

    for ref, (expected, payment_status) in payment_map.items():
        actual = settlements.get(ref)

        if payment_status == "failed" and actual is not None:
            status = "failed_payment_in_settlement"
        elif payment_status == "unknown" and actual is not None:
            status = "unknown_payment_settled"
        elif payment_status == "unknown":
            status = "unknown_payment_missing"
        elif actual is None:
            status = "missing_from_settlement"
        elif actual != expected:
            status = "amount_mismatch"
        else:
            status = "matched"

        results.append(ReconciliationResult(ref, status, expected, actual))

    for ref, amount in settlements.items():
        if ref not in payment_map:
            results.append(
                ReconciliationResult(ref, "unknown_payment", None, amount)
            )

    return results
