"""The callback route fed with the REAL callbacks the TopUpNet mock sends.

The mock POSTs to a small receiver (see conftest.py). Here each captured
callback (real headers, real body) is replayed against PayLink's route.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from paylink.integrations import api
from paylink.integrations.config import get_integration_settings
from paylink.integrations.registry import get_callback_adapter
from paylink.integrations.schemas.biller_schemas import PaymentOutcome, PaymentResult

URL = "/integrations/topupnet/callback"
PHONE = "01012345678"


@pytest.fixture
def route(mock_env, monkeypatch):
    """A client for the route, configured with the same secret the mock uses."""
    monkeypatch.setenv("PAYLINK_TOPUPNET_CALLBACK_SECRET", mock_env.callback_secret)
    get_integration_settings.cache_clear()
    received: list[PaymentResult] = []

    async def handler(result: PaymentResult) -> None:
        received.append(result)

    api.set_payment_result_handler(handler)
    app = FastAPI()
    app.include_router(api.router)
    yield TestClient(app), received
    api.set_payment_result_handler(None)
    get_integration_settings.cache_clear()


def _send(client: TestClient, headers: dict[str, str], body: bytes):
    wanted = {name: value for name, value in headers.items() if name.lower() in ("x-callback-secret", "content-type")}
    return client.post(URL, content=body, headers=wanted)


@pytest.mark.asyncio
async def test_real_success_callback_confirms_the_payment(make_settings, make_payment, wait_for_callback, route) -> None:
    client, received = route
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    payment = make_payment("topupnet", "50.00", phone_number=PHONE)
    await adapter.pay(payment)

    response = _send(client, *wait_for_callback())

    assert response.status_code == 200
    assert [r.outcome for r in received] == [PaymentOutcome.CONFIRMED]
    assert received[0].payment_ref == payment.payment_ref


@pytest.mark.asyncio
async def test_real_failed_callback_refuses_the_payment(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback, route
) -> None:
    client, received = route
    configure_mock(mock_env.topupnet_url, callback_mode="failed")
    await get_callback_adapter("topupnet", settings=make_settings()).pay(
        make_payment("topupnet", "50.00", phone_number=PHONE)
    )

    response = _send(client, *wait_for_callback())

    assert response.status_code == 200
    assert [r.outcome for r in received] == [PaymentOutcome.REFUSED]


@pytest.mark.asyncio
async def test_hard_case_6_end_to_end_duplicate_callback(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback, route
) -> None:
    """The mock really sends "success" twice. Both reach the handler as the same result."""
    client, received = route
    configure_mock(mock_env.topupnet_url, callback_mode="duplicate_success")
    await get_callback_adapter("topupnet", settings=make_settings()).pay(
        make_payment("topupnet", "50.00", phone_number=PHONE)
    )

    first = _send(client, *wait_for_callback())
    second = _send(client, *wait_for_callback())

    assert first.status_code == second.status_code == 200
    assert len(received) == 2
    assert received[0] == received[1]
    assert received[0].outcome is PaymentOutcome.CONFIRMED


@pytest.mark.asyncio
async def test_real_callback_with_a_bad_secret_is_401(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback, route
) -> None:
    client, received = route
    configure_mock(mock_env.topupnet_url, callback_mode="bad_secret")
    await get_callback_adapter("topupnet", settings=make_settings()).pay(
        make_payment("topupnet", "50.00", phone_number=PHONE)
    )

    response = _send(client, *wait_for_callback())

    assert response.status_code == 401
    assert received == []


@pytest.mark.asyncio
async def test_real_malformed_callback_is_400(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback, route
) -> None:
    client, received = route
    configure_mock(mock_env.topupnet_url, callback_mode="malformed")
    await get_callback_adapter("topupnet", settings=make_settings()).pay(
        make_payment("topupnet", "50.00", phone_number=PHONE)
    )

    response = _send(client, *wait_for_callback())

    assert response.status_code == 400
    assert received == []
