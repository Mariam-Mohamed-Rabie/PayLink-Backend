"""Unit tests for utils/http.py: how a network failure is classified.

The classification matters for money: UNREACHABLE means the request never left
PayLink, while TIMEOUT and NETWORK mean the biller may have processed it.
"""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from paylink.integrations.utils.http import BillerTransportError, TransportKind, send_request

pytestmark = pytest.mark.asyncio


async def test_success_returns_the_response(make_client) -> None:
    client = make_client(lambda request: httpx.Response(200, json={"ok": True}))
    response = await send_request(client, "GET", "http://biller.test/x", timeout=1)
    assert response.status_code == 200
    assert response.json() == {"ok": True}


async def test_passes_method_url_and_body_to_the_client(make_client) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200)

    await send_request(make_client(handler), "POST", "http://biller.test/pay", timeout=1, content=b"hello")
    assert seen[0].method == "POST"
    assert str(seen[0].url) == "http://biller.test/pay"
    assert seen[0].content == b"hello"


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (httpx.ConnectError("refused"), TransportKind.UNREACHABLE),
        (httpx.ReadTimeout("slow"), TransportKind.TIMEOUT),
        (httpx.ConnectTimeout("slow"), TransportKind.TIMEOUT),
        (httpx.ReadError("connection reset"), TransportKind.NETWORK),
        (httpx.RemoteProtocolError("server hung up"), TransportKind.NETWORK),
    ],
)
async def test_failures_are_classified(make_client, error: Exception, kind: TransportKind) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(BillerTransportError) as caught:
        await send_request(make_client(handler), "GET", "http://biller.test/x", timeout=1)
    assert caught.value.kind is kind


async def test_hard_total_timeout_stops_a_slow_biller(make_client) -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200)

    started = time.monotonic()
    with pytest.raises(BillerTransportError) as caught:
        await send_request(make_client(slow), "GET", "http://biller.test/x", timeout=0.2)
    assert caught.value.kind is TransportKind.TIMEOUT
    assert time.monotonic() - started < 2  # gave up near 0.2 s, not after 5 s
