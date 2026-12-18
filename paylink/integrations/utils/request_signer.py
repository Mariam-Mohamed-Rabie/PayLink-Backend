"""Request signing for ElectroCo API v2.

ASSUMPTION (not in the brief): the brief only says "every request must be
signed". The algorithm below (HMAC-SHA256, hex, header X-Signature, over
"METHOD\\nPATH\\nBODY") is the TEAM'S ASSUMED CONTRACT, documented in
docs/integrations/biller-contracts.md. If the instructors publish the real
algorithm, only this file changes: the adapter talks to the RequestSigner
protocol and never knows how a signature is made.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Protocol


class RequestSigner(Protocol):
    """Anything that can sign an outgoing request."""

    header_name: str  # the HTTP header that carries the signature

    def sign(self, method: str, path: str, body: bytes) -> str:
        """Return the signature for this exact request."""
        ...


class HmacSha256Signer:
    """HMAC-SHA256 over ``METHOD\\nPATH\\nBODY``, as a lowercase hex string."""

    header_name = "X-Signature"

    def __init__(self, secret: str) -> None:
        if not secret:
            raise ValueError("signing secret must not be empty")
        self._key = secret.encode("utf-8")

    def sign(self, method: str, path: str, body: bytes) -> str:
        message = f"{method.upper()}\n{path}\n".encode() + body
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()
