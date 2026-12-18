"""Shared fixtures for the Biller Integration unit tests.

Unit tests never touch the network. Each test gives the adapter an
``httpx.AsyncClient`` whose transport is a plain Python function (the
"handler"), so the test decides exactly what the biller answers and can look
at exactly what the adapter sent.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from paylink.integrations.schemas.biller_schemas import PaymentRequest

Handler = Callable[[httpx.Request], Any]  # returns httpx.Response (sync or async)


@pytest.fixture
def make_client() -> Callable[[Handler], httpx.AsyncClient]:
    """Build an AsyncClient that answers with ``handler`` instead of the network."""

    def _make(handler: Handler) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    return _make


@pytest.fixture
def no_network() -> Callable[[httpx.Request], httpx.Response]:
    """A handler that fails the test if the adapter sends anything."""

    def _handler(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"no request was expected, but the adapter sent {request.method} {request.url}")

    return _handler


@pytest.fixture
def payment_ref() -> UUID:
    return uuid4()


@pytest.fixture
def make_payment() -> Callable[..., PaymentRequest]:
    """Build a PaymentRequest quickly: make_payment("electroco", "50.00", meter_number="1")."""

    def _make(biller: str, amount: str, ref: UUID | None = None, **inputs: str) -> PaymentRequest:
        return PaymentRequest(ref or uuid4(), biller, "service", Decimal(amount), inputs)

    return _make
