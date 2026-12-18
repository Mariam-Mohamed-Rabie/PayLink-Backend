"""Smoke test: the REAL adapters against the REAL mock servers, over HTTP.

Run from the repository root:
    python -m scripts.smoke_billers

It starts the three mock servers (ports 8001, 8002, 8003) and a tiny callback
receiver (port 8010), runs every scenario below, prints PASS/FAIL for each and
exits with code 1 if anything failed. It uses throw-away secrets generated on
the fly, so nothing secret is stored anywhere.

This is a quick manual check. The automated pytest suite comes in Part 3.
"""

from __future__ import annotations

import asyncio
import os
import queue
import secrets
import subprocess
import sys
import threading
import time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from uuid import uuid4

import httpx

from paylink.integrations.config import BillerIntegrationSettings
from paylink.integrations.errors import CallbackAuthError, CallbackPayloadError
from paylink.integrations.registry import get_adapter, get_callback_adapter
from paylink.integrations.schemas.biller_schemas import (
    ErrorCode,
    InquiryRequest,
    PaymentOutcome,
    PaymentRequest,
)

HOST = "127.0.0.1"
PORTS = {"electroco": 8001, "aquaco": 8002, "topupnet": 8003}
RECEIVER_PORT = 8010
ELECTROCO_SECRET = secrets.token_hex(16)
CALLBACK_SECRET = secrets.token_hex(16)

_results: list[bool] = []


def code_of(result: object) -> ErrorCode | None:
    """The PayLink error code inside a result, or None if it carries no error."""
    error = getattr(result, "error", None)
    return error.code if error else None


def check(label: str, ok: bool, detail: object = "") -> None:
    _results.append(ok)
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if not ok else ""))


# --- callback receiver (stands in for PayLink's callback endpoint) --------------

received: queue.Queue[tuple[dict[str, str], bytes]] = queue.Queue()


class _Receiver(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - name required by BaseHTTPRequestHandler
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        received.put(({k: v for k, v in self.headers.items()}, body))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_args: object) -> None:  # keep the output clean
        pass


def start_receiver() -> HTTPServer:
    server = HTTPServer((HOST, RECEIVER_PORT), _Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def next_callback(timeout: float = 5.0) -> tuple[dict[str, str], bytes]:
    return received.get(timeout=timeout)


# --- mock servers -----------------------------------------------------------

def start_mocks() -> list[subprocess.Popen]:
    env = {
        **os.environ,
        "MOCK_ELECTROCO_SIGNING_SECRET": ELECTROCO_SECRET,
        "MOCK_TOPUPNET_CALLBACK_SECRET": CALLBACK_SECRET,
    }
    procs = []
    for name, port in PORTS.items():
        cmd = [sys.executable, "-m", "uvicorn", f"mock_servers.{name}.main:app",
               "--host", HOST, "--port", str(port), "--log-level", "warning"]
        procs.append(subprocess.Popen(cmd, env=env))
    deadline = time.monotonic() + 15
    for port in PORTS.values():
        while True:
            try:
                if httpx.get(f"http://{HOST}:{port}/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError(f"mock on port {port} did not start")
            time.sleep(0.2)
    return procs


def settings(version: str = "v1", timeout: float = 5.0, secret: str | None = None) -> BillerIntegrationSettings:
    return BillerIntegrationSettings(
        biller_timeout_seconds=timeout,
        electroco_base_url=f"http://{HOST}:{PORTS['electroco']}",
        electroco_api_version=version,
        electroco_signing_secret=secret or ELECTROCO_SECRET,
        aquaco_base_url=f"http://{HOST}:{PORTS['aquaco']}",
        topupnet_base_url=f"http://{HOST}:{PORTS['topupnet']}",
        topupnet_callback_url=f"http://{HOST}:{RECEIVER_PORT}/callback",
        topupnet_callback_secret=CALLBACK_SECRET,
    )


async def control(biller: str, **config: object) -> None:
    async with httpx.AsyncClient() as client:
        await client.post(f"http://{HOST}:{PORTS[biller]}/_mock/config", json=config)


async def reset_all() -> None:
    async with httpx.AsyncClient() as client:
        for port in PORTS.values():
            await client.post(f"http://{HOST}:{port}/_mock/reset")
    while not received.empty():
        received.get_nowait()


def pay_request(biller: str, service: str, amount: str, **inputs: str) -> PaymentRequest:
    return PaymentRequest(uuid4(), biller, service, Decimal(amount), inputs)


# --- scenarios ----------------------------------------------------------------

async def electroco(version: str) -> None:
    print(f"\nElectroCo API {version}")
    adapter = get_adapter("electroco", settings=settings(version))
    inquiry = await adapter.inquire(InquiryRequest("electroco", "electricity", {"meter_number": "123456"}))
    check("inquiry returns the bill (350.00 EGP)", inquiry.ok and inquiry.amount_due == Decimal("350.00"), inquiry)
    inquiry = await adapter.inquire(InquiryRequest("electroco", "electricity", {"meter_number": "404404"}))
    check("unknown meter -> CUSTOMER_NOT_FOUND", code_of(inquiry) is ErrorCode.CUSTOMER_NOT_FOUND, inquiry)

    request = pay_request("electroco", "electricity", "350.00", meter_number="123456")
    paid = await adapter.pay(request)
    check("payment -> CONFIRMED", paid.outcome is PaymentOutcome.CONFIRMED, paid)
    again = await adapter.pay(request)
    check("same payment sent twice -> CONFIRMED again (idempotent)", again.outcome is PaymentOutcome.CONFIRMED, again)
    status = await adapter.query_status(request.payment_ref)
    check("query_status -> CONFIRMED", status.outcome is PaymentOutcome.CONFIRMED, status)
    status = await adapter.query_status(uuid4())
    check("query_status of a payment it never saw -> UNKNOWN (never auto-fail)",
          status.outcome is PaymentOutcome.UNKNOWN and status.error is None, status)

    declined = await adapter.pay(pay_request("electroco", "electricity", "50.00", meter_number="999999"))
    check("declined payment -> REFUSED", declined.outcome is PaymentOutcome.REFUSED, declined)
    crashed = await adapter.pay(pay_request("electroco", "electricity", "50.00", meter_number="500500"))
    check("ElectroCo HTTP 500 on payment -> UNKNOWN (not REFUSED)", crashed.outcome is PaymentOutcome.UNKNOWN, crashed)


async def electroco_v2_signature() -> None:
    print("\nElectroCo v2 signing and timeout")
    wrong = get_adapter("electroco", settings=settings("v2", secret="not-the-right-secret"))
    inquiry = await wrong.inquire(InquiryRequest("electroco", "electricity", {"meter_number": "123456"}))
    check("wrong signing secret -> AUTH_FAILED", code_of(inquiry) is ErrorCode.AUTH_FAILED, inquiry)
    paid = await wrong.pay(pay_request("electroco", "electricity", "50.00", meter_number="123456"))
    check("wrong signature on payment -> REFUSED (nothing was processed)", paid.outcome is PaymentOutcome.REFUSED, paid)

    slow = get_adapter("electroco", settings=settings("v2", timeout=0.5))
    await control("electroco", delay_seconds=2)
    started = time.monotonic()
    result = await slow.pay(pay_request("electroco", "electricity", "50.00", meter_number="123456"))
    elapsed = time.monotonic() - started
    check("slow biller -> UNKNOWN with TIMEOUT (hard case #2, scaled down)",
          result.outcome is PaymentOutcome.UNKNOWN and code_of(result) is ErrorCode.TIMEOUT, result)
    check("adapter gave up near the timeout, not after the biller's delay", elapsed < 1.5, f"{elapsed:.2f}s")
    await control("electroco", delay_seconds=0)


async def aquaco() -> None:
    print("\nAquaCo (SOAP-style XML)")
    adapter = get_adapter("aquaco", settings=settings())
    inquiry = await adapter.inquire(InquiryRequest("aquaco", "water", {"account_number": "778899"}))
    check("inquiry returns the bill (120.50 EGP)", inquiry.ok and inquiry.amount_due == Decimal("120.50"), inquiry)
    inquiry = await adapter.inquire(InquiryRequest("aquaco", "water", {"account_number": "404404"}))
    check("unknown account -> CUSTOMER_NOT_FOUND", code_of(inquiry) is ErrorCode.CUSTOMER_NOT_FOUND, inquiry)
    inquiry = await adapter.inquire(InquiryRequest("aquaco", "water", {"account_number": "<x>&"}))
    check("XML-looking account number rejected before sending", code_of(inquiry) is ErrorCode.INVALID_INPUT, inquiry)

    request = pay_request("aquaco", "water", "120.50", account_number="778899")
    paid = await adapter.pay(request)
    check("payment -> CONFIRMED", paid.outcome is PaymentOutcome.CONFIRMED, paid)
    status = await adapter.query_status(request.payment_ref)
    check("query_status -> CONFIRMED", status.outcome is PaymentOutcome.CONFIRMED, status)

    over = await adapter.pay(pay_request("aquaco", "water", "200.00", account_number="778899"))
    check("payment above the bill -> REFUSED / AMOUNT_MISMATCH (hard case #3)",
          over.outcome is PaymentOutcome.REFUSED and code_of(over) is ErrorCode.AMOUNT_MISMATCH, over)
    declined = await adapter.pay(pay_request("aquaco", "water", "50.00", account_number="999999"))
    check("declined payment -> REFUSED", declined.outcome is PaymentOutcome.REFUSED, declined)
    crashed = await adapter.pay(pay_request("aquaco", "water", "50.00", account_number="500500"))
    check("AquaCo internal error 9000 on payment -> UNKNOWN", crashed.outcome is PaymentOutcome.UNKNOWN, crashed)

    await control("aquaco", mode="malformed")
    garbled = await adapter.pay(pay_request("aquaco", "water", "50.00", account_number="778899"))
    check("answer that is not XML -> UNKNOWN / INVALID_RESPONSE",
          garbled.outcome is PaymentOutcome.UNKNOWN and code_of(garbled) is ErrorCode.INVALID_RESPONSE, garbled)
    await control("aquaco", mode="unavailable")
    down = await adapter.inquire(InquiryRequest("aquaco", "water", {"account_number": "778899"}))
    check("HTTP 503 on inquiry -> BILLER_UNAVAILABLE", code_of(down) is ErrorCode.BILLER_UNAVAILABLE, down)
    await control("aquaco", mode="normal")


async def topupnet() -> None:
    print("\nTopUpNet (asynchronous + callbacks)")
    adapter = get_callback_adapter("topupnet", settings=settings())
    phone_ok, phone_bad = {"phone_number": "01012345678"}, {"phone_number": "123"}
    fifty = Decimal("50.00")
    inquiry = await adapter.inquire(InquiryRequest("topupnet", "mobile_topup", phone_ok, fifty))
    check("inquiry only validates and echoes the amount", inquiry.ok and inquiry.amount_due == fifty, inquiry)
    inquiry = await adapter.inquire(InquiryRequest("topupnet", "mobile_topup", phone_bad, fifty))
    check("bad phone number -> INVALID_INPUT", code_of(inquiry) is ErrorCode.INVALID_INPUT, inquiry)

    request = pay_request("topupnet", "mobile_topup", "50.00", phone_number="01012345678")
    accepted = await adapter.pay(request)
    check("payment -> ACCEPTED, NOT confirmed", accepted.outcome is PaymentOutcome.ACCEPTED, accepted)
    headers, body = next_callback()
    result = adapter.parse_callback(headers, body)
    check("success callback -> CONFIRMED for the same payment",
          result.outcome is PaymentOutcome.CONFIRMED and result.payment_ref == request.payment_ref, result)
    status = await adapter.query_status(request.payment_ref)
    check("query_status after the callback -> CONFIRMED", status.outcome is PaymentOutcome.CONFIRMED, status)

    async def callbacks_for(plan: str, expected: int) -> list[tuple[dict[str, str], bytes]]:
        await control("topupnet", callback_mode=plan)
        req = pay_request("topupnet", "mobile_topup", "50.00", phone_number="01012345678")
        await adapter.pay(req)
        got = [next_callback() for _ in range(expected)]
        return got

    got = await callbacks_for("failed", 1)
    result = adapter.parse_callback(*got[0])
    check("failed callback -> REFUSED", result.outcome is PaymentOutcome.REFUSED and result.error is not None, result)

    got = await callbacks_for("duplicate_success", 2)
    first, second = (adapter.parse_callback(*c) for c in got)
    check("duplicate callback: adapter translates both (ignoring the 2nd is Payment Processing's job)",
          first == second and first.outcome is PaymentOutcome.CONFIRMED, (first, second))

    got = await callbacks_for("bad_secret", 1)
    try:
        adapter.parse_callback(*got[0])
        check("callback with a wrong secret is rejected", False)
    except CallbackAuthError:
        check("callback with a wrong secret is rejected (CallbackAuthError)", True)
    headers, body = got[0]
    try:
        adapter.parse_callback({k: v for k, v in headers.items() if k.lower() != "x-callback-secret"}, body)
        check("callback with NO secret is rejected", False)
    except CallbackAuthError:
        check("callback with NO secret is rejected (CallbackAuthError)", True)

    got = await callbacks_for("malformed", 1)
    try:
        adapter.parse_callback(got[0][0] | {"x-callback-secret": CALLBACK_SECRET}, got[0][1])
        check("callback with a body that is not JSON is rejected", False)
    except CallbackPayloadError:
        check("callback with a body that is not JSON is rejected (CallbackPayloadError)", True)

    await control("topupnet", callback_mode="none")
    quiet = pay_request("topupnet", "mobile_topup", "50.00", phone_number="01012345678")
    await adapter.pay(quiet)
    await asyncio.sleep(0.6)
    status = await adapter.query_status(quiet.payment_ref)
    check("no callback ever arrives -> status stays ACCEPTED", status.outcome is PaymentOutcome.ACCEPTED, status)

    await control("topupnet", callback_mode="success")
    again = await adapter.pay(request)
    check("same payment sent twice -> ACCEPTED again, no 2nd callback", again.outcome is PaymentOutcome.ACCEPTED, again)
    await asyncio.sleep(0.6)
    check("...and indeed no extra callback was sent", received.empty())

    refused = await adapter.pay(pay_request("topupnet", "mobile_topup", "900.00", phone_number="01012345678"))
    check("amount rejected by TopUpNet (HTTP 400) -> REFUSED", refused.outcome is PaymentOutcome.REFUSED, refused)


async def biller_down() -> None:
    print("\nBiller not reachable at all")
    closed = settings()
    closed = closed.model_copy(update={"electroco_base_url": f"http://{HOST}:9"})  # nothing listens on port 9
    adapter = get_adapter("electroco", settings=closed)
    paid = await adapter.pay(pay_request("electroco", "electricity", "50.00", meter_number="123456"))
    check("connection refused on payment -> REFUSED / BILLER_UNAVAILABLE (request never left)",
          paid.outcome is PaymentOutcome.REFUSED and code_of(paid) is ErrorCode.BILLER_UNAVAILABLE, paid)
    inquiry = await adapter.inquire(InquiryRequest("electroco", "electricity", {"meter_number": "123456"}))
    check("connection refused on inquiry -> BILLER_UNAVAILABLE",
          code_of(inquiry) is ErrorCode.BILLER_UNAVAILABLE, inquiry)


async def run() -> None:
    await electroco("v1")
    await reset_all()
    await electroco("v2")
    await electroco_v2_signature()
    await reset_all()
    await aquaco()
    await reset_all()
    await topupnet()
    await biller_down()


def main() -> int:
    receiver = start_receiver()
    procs = start_mocks()
    try:
        asyncio.run(run())
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            proc.wait(timeout=5)
        receiver.shutdown()
    failed = _results.count(False)
    print(f"\n{len(_results) - failed}/{len(_results)} checks passed" + (f", {failed} FAILED" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
