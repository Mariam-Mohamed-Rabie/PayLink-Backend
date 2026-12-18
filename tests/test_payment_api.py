
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db, get_payment_service
from app.main import app


@pytest.fixture
def client():
    db = MagicMock()
    payment_service = MagicMock()

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_payment_service] = (
        lambda: payment_service
    )

    with TestClient(app) as test_client:
        yield test_client, db, payment_service

    app.dependency_overrides.clear()


def make_payment(**overrides):
    data = {
        "payment_id": 1,
        "customer_id": 10,
        "agent_id": None,
        "service_id": 2,
        "payment_reference": "payment-ref-123",
        "idempotency_key": "request-123",
        "amount": Decimal("100.00"),
        "fee": Decimal("2.50"),
        "total_amount": Decimal("102.50"),
        "status": "Completed",
        "failure_reason": None,
        "retry_count": 0,
        "next_retry_at": None,
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
    }

    data.update(overrides)

    return SimpleNamespace(**data)


def test_create_payment_success(client):
    test_client, db, payment_service = client

    def create_payment_side_effect(payment, input_data):
        payment.payment_id = 1
        payment.fee = Decimal("2.50")
        payment.total_amount = Decimal("102.50")
        payment.status = "Completed"
        payment.failure_reason = None
        payment.retry_count = 0
        payment.next_retry_at = None
        payment.created_at = datetime.now(UTC)
        payment.updated_at = datetime.now(UTC)

        return payment

    payment_service.create_payment.side_effect = (
        create_payment_side_effect
    )

    response = test_client.post(
        "/api/v1/payments",
        json={
            "customer_id": 10,
            "service_id": 2,
            "amount": "100.00",
            "idempotency_key": "request-123",
            "input_data": {
                "account_number": "123456789"
            },
        },
    )

    assert response.status_code == 201
    assert response.json()["payment_id"] == 1
    assert response.json()["customer_id"] == 10
    assert response.json()["fee"] == "2.50"
    assert response.json()["total_amount"] == "102.50"

    payment_service.create_payment.assert_called_once()
    db.commit.assert_called_once()
    db.refresh.assert_called_once()


def test_create_payment_invalid_customer_id(client):
    test_client, db, payment_service = client

    response = test_client.post(
        "/api/v1/payments",
        json={
            "customer_id": 0,
            "service_id": 2,
            "amount": "100.00",
            "idempotency_key": "request-123",
        },
    )

    assert response.status_code == 422
    payment_service.create_payment.assert_not_called()
    db.commit.assert_not_called()


def test_create_payment_invalid_amount(client):
    test_client, _db, payment_service = client

    response = test_client.post(
        "/api/v1/payments",
        json={
            "customer_id": 10,
            "service_id": 2,
            "amount": "-50.00",
            "idempotency_key": "request-123",
        },
    )

    assert response.status_code == 422
    payment_service.create_payment.assert_not_called()


def test_create_payment_value_error_returns_400(client):
    test_client, db, payment_service = client

    payment_service.create_payment.side_effect = ValueError(
        "Service not found."
    )

    response = test_client.post(
        "/api/v1/payments",
        json={
            "customer_id": 10,
            "service_id": 999,
            "amount": "100.00",
            "idempotency_key": "request-123",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Service not found."
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_create_payment_unexpected_error_rolls_back(client):
    test_client, db, payment_service = client

    payment_service.create_payment.side_effect = RuntimeError(
        "Unexpected error."
    )

    with pytest.raises(RuntimeError, match="Unexpected error."):
        test_client.post(
            "/api/v1/payments",
            json={
                "customer_id": 10,
                "service_id": 2,
                "amount": "100.00",
                "idempotency_key": "request-123",
            },
        )

    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_get_payment_success(client):
    test_client, db, _payment_service = client

    payment = make_payment()
    db.execute.return_value.scalar_one_or_none.return_value = payment

    response = test_client.get(
        "/api/v1/payments/payment-ref-123"
    )

    assert response.status_code == 200
    assert response.json()["payment_reference"] == (
        "payment-ref-123"
    )
    assert response.json()["status"] == "Completed"


def test_get_payment_not_found(client):
    test_client, db, _payment_service = client

    db.execute.return_value.scalar_one_or_none.return_value = None

    response = test_client.get(
        "/api/v1/payments/unknown-reference"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Payment not found."


def test_get_payment_status_success(client):
    test_client, db, _payment_service = client

    payment = make_payment(
        status="FundsHeld",
        failure_reason=None,
        retry_count=0,
    )

    db.execute.return_value.scalar_one_or_none.return_value = payment

    response = test_client.get(
        "/api/v1/payments/payment-ref-123/status"
    )

    assert response.status_code == 200
    assert response.json()["payment_reference"] == (
        "payment-ref-123"
    )
    assert response.json()["status"] == "FundsHeld"


def test_get_payment_status_not_found(client):
    test_client, db, _payment_service = client

    db.execute.return_value.scalar_one_or_none.return_value = None

    response = test_client.get(
        "/api/v1/payments/unknown-reference/status"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Payment not found."
