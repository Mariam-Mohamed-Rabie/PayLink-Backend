"""Fixtures for the Biller Integration tests that use the REAL mock servers.

Once per test session this starts, as separate processes on free ports:

* the ElectroCo, AquaCo and TopUpNet mock servers (uvicorn), and
* a tiny HTTP receiver that stands in for PayLink's callback endpoint.

The adapters under test talk to them over real HTTP. Throw-away secrets are
generated on the fly, so nothing secret is stored anywhere. Before every test
the mocks are reset, so tests do not depend on each other or on their order.
"""

from __future__ import annotations

import os
import queue
import secrets
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from paylink.integrations.config import BillerIntegrationSettings
from paylink.integrations.schemas.biller_schemas import PaymentRequest

REPO_ROOT = Path(__file__).resolve().parents[3]
HOST = "127.0.0.1"

Callback = tuple[dict[str, str], bytes]


@dataclass(frozen=True)
class MockEnv:
    electroco_url: str
    aquaco_url: str
    topupnet_url: str
    receiver_url: str
    electroco_secret: str
    callback_secret: str
    callbacks: queue.Queue[Callback]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def _make_receiver(callbacks: queue.Queue[Callback], port: int) -> HTTPServer:
    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 - name required by BaseHTTPRequestHandler
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            callbacks.put((dict(self.headers.items()), body))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args: object) -> None:  # keep the test output clean
            pass

    return HTTPServer((HOST, port), Receiver)


def _wait_until_healthy(url: str) -> None:
    deadline = time.monotonic() + 20
    while True:
        try:
            if httpx.get(f"{url}/health", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() > deadline:
            raise RuntimeError(f"mock server at {url} did not start in 20 seconds")
        time.sleep(0.2)


@pytest.fixture(scope="session")
def mock_env() -> Iterator[MockEnv]:
    env_secrets = {"electroco": secrets.token_hex(16), "callback": secrets.token_hex(16)}
    ports = {name: _free_port() for name in ("electroco", "aquaco", "topupnet", "receiver")}
    callbacks: queue.Queue[Callback] = queue.Queue()

    receiver = _make_receiver(callbacks, ports["receiver"])
    threading.Thread(target=receiver.serve_forever, daemon=True).start()

    process_env = {
        **os.environ,
        "MOCK_ELECTROCO_SIGNING_SECRET": env_secrets["electroco"],
        "MOCK_TOPUPNET_CALLBACK_SECRET": env_secrets["callback"],
    }
    processes = []
    for name in ("electroco", "aquaco", "topupnet"):
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            f"mock_servers.{name}.main:app",
            "--host",
            HOST,
            "--port",
            str(ports[name]),
            "--log-level",
            "warning",
        ]
        processes.append(
            subprocess.Popen(
                command, cwd=REPO_ROOT, env=process_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        )
    urls = {name: f"http://{HOST}:{ports[name]}" for name in ports}
    try:
        for name in ("electroco", "aquaco", "topupnet"):
            _wait_until_healthy(urls[name])
        yield MockEnv(
            electroco_url=urls["electroco"],
            aquaco_url=urls["aquaco"],
            topupnet_url=urls["topupnet"],
            receiver_url=f"{urls['receiver']}/callback",
            electroco_secret=env_secrets["electroco"],
            callback_secret=env_secrets["callback"],
            callbacks=callbacks,
        )
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        receiver.shutdown()
        receiver.server_close()


@pytest.fixture(autouse=True)
def reset_mocks(mock_env: MockEnv) -> None:
    """Every test starts from a clean slate."""
    for url in (mock_env.electroco_url, mock_env.aquaco_url, mock_env.topupnet_url):
        httpx.post(f"{url}/_mock/reset", timeout=5).raise_for_status()
    while not mock_env.callbacks.empty():
        mock_env.callbacks.get_nowait()


@pytest.fixture
def make_settings(mock_env: MockEnv) -> Callable[..., BillerIntegrationSettings]:
    """Settings that point every adapter at the running mocks."""

    def _make(version: str = "v1", timeout: float = 5.0, signing_secret: str | None = None):
        return BillerIntegrationSettings(
            biller_timeout_seconds=timeout,
            electroco_base_url=mock_env.electroco_url,
            electroco_api_version=version,
            electroco_signing_secret=signing_secret or mock_env.electroco_secret,
            aquaco_base_url=mock_env.aquaco_url,
            topupnet_base_url=mock_env.topupnet_url,
            topupnet_callback_url=mock_env.receiver_url,
            topupnet_callback_secret=mock_env.callback_secret,
        )

    return _make


@pytest.fixture
def configure_mock() -> Callable[..., None]:
    """configure_mock(url, delay_seconds=2) changes how a mock behaves (its /_mock/config endpoint)."""

    def _configure(base_url: str, **config: object) -> None:
        httpx.post(f"{base_url}/_mock/config", json=config, timeout=5).raise_for_status()

    return _configure


@pytest.fixture
def wait_for_callback(mock_env: MockEnv) -> Callable[..., Callback]:
    """Wait until TopUpNet calls PayLink back; returns (headers, body)."""

    def _wait(timeout: float = 5.0) -> Callback:
        try:
            return mock_env.callbacks.get(timeout=timeout)
        except queue.Empty:
            pytest.fail(f"no callback arrived within {timeout} seconds")

    return _wait


@pytest.fixture
def make_payment() -> Callable[..., PaymentRequest]:
    def _make(biller: str, amount: str, **inputs: str) -> PaymentRequest:
        return PaymentRequest(uuid4(), biller, "service", Decimal(amount), inputs)

    return _make
