"""The TopUpNet callback route: status codes and what reaches Payment Processing.

No network and no database: a small FastAPI app with only this router, a fake
result handler, and a secret set through the environment.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from paylink.integrations import api
from paylink.integrations.config import get_integration_settings
from paylink.integrations.schemas.biller_schemas import ErrorCode, PaymentOutcome, PaymentResult

SECRET = "unit-test-callback-secret"
URL = "/integrations/topupnet/callback"
GOOD_HEADERS = {"X-Callback-Secret": SECRET, "Content-Type": "application/json"}


def body(status: str = "success", reference: str | None = None, **extra: str) -> bytes:
    payload = {"reference": reference or str(uuid4()), "topupnet_reference": "TN-1", "status": status, **extra}
    return json.dumps(payload).encode()


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("PAYLINK_TOPUPNET_CALLBACK_SECRET", SECRET)
    get_integration_settings.cache_clear()
    yield
    get_integration_settings.cache_clear()
    api.set_payment_result_handler(None)


@pytest.fixture
def received() -> list[PaymentResult]:
    """Registers a handler that records every result it is given."""
    results: list[PaymentResult] = []

    async def handler(result: PaymentResult) -> None:
        results.append(result)

    api.set_payment_result_handler(handler)
    return results


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.include_router(api.router)
    return TestClient(app)


def test_success_callback_reaches_the_handler(client: TestClient, received: list[PaymentResult]) -> None:
    reference = str(uuid4())
    response = client.post(URL, content=body("success", reference), headers=GOOD_HEADERS)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert len(received) == 1
    assert str(received[0].payment_ref) == reference
    assert received[0].outcome is PaymentOutcome.CONFIRMED
    assert received[0].biller_reference == "TN-1"


def test_failed_callback_is_a_refusal(client: TestClient, received: list[PaymentResult]) -> None:
    response = client.post(URL, content=body("failed", reason_code="OPERATOR_REJECTED"), headers=GOOD_HEADERS)

    assert response.status_code == 200
    assert received[0].outcome is PaymentOutcome.REFUSED
    assert received[0].error is not None
    assert received[0].error.code is ErrorCode.BILLER_REFUSED


def test_hard_case_6_duplicate_callback_is_handed_over_twice_identically(
    client: TestClient, received: list[PaymentResult]
) -> None:
    """Same callback twice: both answered 200 and both give the handler the same result.

    The route keeps no state. Ignoring the second one is the handler's job.
    """
    payload = body("success", str(uuid4()))
    first = client.post(URL, content=payload, headers=GOOD_HEADERS)
    second = client.post(URL, content=payload, headers=GOOD_HEADERS)

    assert first.status_code == second.status_code == 200
    assert len(received) == 2
    assert received[0] == received[1]


def test_wrong_secret_is_401_and_nothing_is_handled(client: TestClient, received: list[PaymentResult]) -> None:
    response = client.post(URL, content=body(), headers={**GOOD_HEADERS, "X-Callback-Secret": "wrong"})

    assert response.status_code == 401
    assert received == []


def test_missing_secret_is_401(client: TestClient, received: list[PaymentResult]) -> None:
    response = client.post(URL, content=body(), headers={"Content-Type": "application/json"})

    assert response.status_code == 401
    assert received == []


@pytest.mark.parametrize(
    "payload",
    [
        b"not json at all",
        b"[1, 2, 3]",
        json.dumps({"reference": "not-a-uuid", "status": "success"}).encode(),
        json.dumps({"reference": str(uuid4()), "status": "pending"}).encode(),
        json.dumps({"status": "success"}).encode(),
    ],
)
def test_malformed_body_is_400(client: TestClient, received: list[PaymentResult], payload: bytes) -> None:
    response = client.post(URL, content=payload, headers=GOOD_HEADERS)

    assert response.status_code == 400
    assert received == []


def test_oversized_body_is_413_before_anything_else(client: TestClient, received: list[PaymentResult]) -> None:
    huge = b"x" * (api.MAX_CALLBACK_BYTES + 1)
    response = client.post(URL, content=huge, headers=GOOD_HEADERS)

    assert response.status_code == 413
    assert received == []


def test_without_a_handler_nothing_is_acknowledged(client: TestClient) -> None:
    api.set_payment_result_handler(None)
    response = client.post(URL, content=body(), headers=GOOD_HEADERS)

    assert response.status_code == 503  # TopUpNet must not believe we processed it


def test_a_failing_handler_is_a_500_so_the_biller_can_retry(client: TestClient) -> None:
    async def broken(_result: PaymentResult) -> None:
        raise RuntimeError("database is down")

    api.set_payment_result_handler(broken)
    response = client.post(URL, content=body(), headers=GOOD_HEADERS)

    assert response.status_code == 500
    assert "database" not in response.text  # internal details are not leaked


def test_secret_not_configured_is_503(
    client: TestClient, received: list[PaymentResult], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PAYLINK_TOPUPNET_CALLBACK_SECRET")
    get_integration_settings.cache_clear()

    response = client.post(URL, content=body(), headers=GOOD_HEADERS)

    assert response.status_code == 503
    assert received == []


def test_route_is_part_of_the_real_application() -> None:
    """The real app answers on this URL (404 would mean the router is not included)."""
    from paylink.app import create_app

    response = TestClient(create_app()).post(URL, content=body(), headers={**GOOD_HEADERS, "X-Callback-Secret": "x"})

    assert response.status_code == 401
