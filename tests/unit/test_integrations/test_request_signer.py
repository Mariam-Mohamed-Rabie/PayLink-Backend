"""Unit tests for utils/request_signer.py (the ASSUMED HMAC-SHA256 contract)."""

from __future__ import annotations

import hashlib
import hmac

import pytest

from paylink.integrations.utils.request_signer import HmacSha256Signer, RequestSigner

SECRET = "unit-test-secret"
BODY = b'{"meterNo":"123456"}'


def expected_signature(method: str, path: str, body: bytes, secret: str = SECRET) -> str:
    """Computed independently of the class under test."""
    message = f"{method}\n{path}\n".encode() + body
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def test_signature_matches_the_documented_algorithm() -> None:
    signer = HmacSha256Signer(SECRET)
    assert signer.sign("POST", "/api/v2/inquiry", BODY) == expected_signature("POST", "/api/v2/inquiry", BODY)


def test_signature_is_lowercase_hex_of_sha256_length() -> None:
    signature = HmacSha256Signer(SECRET).sign("POST", "/x", BODY)
    assert len(signature) == 64
    assert signature == signature.lower()
    int(signature, 16)  # raises ValueError if it is not hex


def test_method_is_case_insensitive() -> None:
    signer = HmacSha256Signer(SECRET)
    assert signer.sign("post", "/x", BODY) == signer.sign("POST", "/x", BODY)


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/v2/inquiry", BODY),  # other method
        ("POST", "/api/v2/payments", BODY),  # other path
        ("POST", "/api/v2/inquiry", b'{"meterNo":"654321"}'),  # other body
    ],
)
def test_changing_anything_changes_the_signature(method: str, path: str, body: bytes) -> None:
    signer = HmacSha256Signer(SECRET)
    assert signer.sign(method, path, body) != signer.sign("POST", "/api/v2/inquiry", BODY)


def test_different_secret_gives_different_signature() -> None:
    assert HmacSha256Signer("a").sign("POST", "/x", BODY) != HmacSha256Signer("b").sign("POST", "/x", BODY)


def test_empty_body_is_allowed_for_get_requests() -> None:
    assert HmacSha256Signer(SECRET).sign("GET", "/x", b"") == expected_signature("GET", "/x", b"")


def test_empty_secret_is_rejected() -> None:
    with pytest.raises(ValueError):
        HmacSha256Signer("")


def test_header_name_and_protocol() -> None:
    signer: RequestSigner = HmacSha256Signer(SECRET)  # type checks against the Protocol
    assert signer.header_name == "X-Signature"
