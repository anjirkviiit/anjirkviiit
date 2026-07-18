import uuid

import jwt

from backend.app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_is_salted_and_verifiable() -> None:
    first = hash_password("a-secure-password")
    second = hash_password("a-secure-password")

    assert first != second
    assert verify_password("a-secure-password", first)
    assert not verify_password("wrong-password", first)


def test_access_token_contains_tenant_and_identity() -> None:
    user_id, organization_id = uuid.uuid4(), uuid.uuid4()
    token = create_access_token(user_id, organization_id, "owner")

    payload = decode_access_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["org"] == str(organization_id)
    assert payload["role"] == "owner"


def test_modified_token_is_rejected() -> None:
    token = create_access_token(uuid.uuid4(), uuid.uuid4(), "owner")

    try:
        decode_access_token(f"{token[:-1]}x")
    except jwt.InvalidTokenError:
        pass
    else:
        raise AssertionError("modified token must not be accepted")
