from __future__ import annotations

from app.security import (
    hash_author,
    hash_password,
    sign_session,
    verify_password,
    verify_session,
)


def test_password_hash_and_verify():
    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("pbkdf2_sha256$")
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong", hashed)


def test_session_tamper_detection():
    token, csrf = sign_session("admin")
    payload = verify_session(token)
    assert payload and payload["u"] == "admin" and payload["csrf"] == csrf
    assert verify_session(token[:-2] + "aa") is None
    assert verify_session("garbage") is None


def test_author_hash_is_stable_and_private():
    first = hash_author("discord-user-42")
    second = hash_author("discord-user-42")
    assert first == second
    assert "discord-user-42" not in first
    assert len(first) == 32
