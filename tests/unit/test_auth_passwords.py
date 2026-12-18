import time

import jwt
import pytest

from paylink.accounts.auth import InvalidTokenError, create_access_token, decode_token
from paylink.accounts.domain import Role
from paylink.accounts.passwords import hash_password, verify_password
from paylink.config import Settings

S = Settings(jwt_secret="unit-test-secret-at-least-32-characters-long", bcrypt_rounds=4)


def test_hash_is_not_plaintext_and_verifies():
    h = hash_password("abcdef12", rounds=4)
    assert h != "abcdef12"
    assert verify_password("abcdef12", h)
    assert not verify_password("wrong-pass1", h)


def test_same_password_gets_different_hashes():
    assert hash_password("abcdef12", rounds=4) != hash_password("abcdef12", rounds=4)


def test_verify_with_garbage_hash_returns_false():
    assert verify_password("abcdef12", "not-a-bcrypt-hash") is False


def test_token_roundtrip():
    token = create_access_token(user_id=7, role=Role.AGENT, settings=S)
    payload = decode_token(token, settings=S)
    assert payload["sub"] == "7"
    assert payload["role"] == "agent"


def test_token_signed_with_other_secret_rejected():
    other = Settings(jwt_secret="another-secret-at-least-32-characters-long")
    token = create_access_token(user_id=1, role=Role.CUSTOMER, settings=other)
    with pytest.raises(InvalidTokenError):
        decode_token(token, settings=S)


def test_expired_token_rejected():
    now = int(time.time())
    token = jwt.encode({"sub": "1", "role": "customer", "exp": now - 10}, S.jwt_secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_token(token, settings=S)


def test_token_missing_claims_rejected():
    token = jwt.encode({"sub": "1", "exp": int(time.time()) + 60}, S.jwt_secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_token(token, settings=S)


def test_garbage_token_rejected():
    with pytest.raises(InvalidTokenError):
        decode_token("abc.def.ghi", settings=S)
