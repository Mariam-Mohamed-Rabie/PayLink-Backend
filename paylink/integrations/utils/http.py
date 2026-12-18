"""One place that sends HTTP requests to billers.

Why it exists: every adapter must (1) never wait longer than the biller
timeout and (2) tell apart the different ways a network call can fail,
because they mean different things for money:

* TIMEOUT      no answer in time        -> the biller MAY have processed it
* NETWORK      connection broke midway  -> the biller MAY have processed it
* UNREACHABLE  could not connect at all -> the request never left PayLink

httpx timeouts apply per phase (connect, read, ...), so a slow trickle could
exceed them. ``asyncio.timeout`` adds a hard limit on the whole call.
"""

from __future__ import annotations

import asyncio
from enum import StrEnum

import httpx


class TransportKind(StrEnum):
    TIMEOUT = "timeout"
    NETWORK = "network"
    UNREACHABLE = "unreachable"


class BillerTransportError(Exception):
    """Internal to the adapters: they turn it into a result, never re-raise it."""

    def __init__(self, kind: TransportKind, detail: str) -> None:
        super().__init__(f"{kind.value}: {detail}")
        self.kind = kind
        self.detail = detail


async def send_request(
    client: httpx.AsyncClient | None,
    method: str,
    url: str,
    *,
    timeout: float,
    **kwargs: object,
) -> httpx.Response:
    """Send one request, within ``timeout`` seconds in total.

    ``client`` is injected so tests can supply their own (e.g. with a mock
    transport). Without one, a short-lived client is used for this call.
    """
    try:
        async with asyncio.timeout(timeout):
            if client is not None:
                return await client.request(method, url, timeout=timeout, **kwargs)
            async with httpx.AsyncClient() as own_client:
                return await own_client.request(method, url, timeout=timeout, **kwargs)
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise BillerTransportError(TransportKind.TIMEOUT, f"no answer within {timeout}s") from exc
    except httpx.ConnectError as exc:
        raise BillerTransportError(TransportKind.UNREACHABLE, str(exc) or "connection failed") from exc
    except httpx.TransportError as exc:
        raise BillerTransportError(TransportKind.NETWORK, str(exc) or type(exc).__name__) from exc
