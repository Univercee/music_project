"""What passwords may be, how long wrong ones make an account wait, and the second
factor's codes and seal: the parts, without the database."""

from __future__ import annotations

import hashlib
import hmac
import struct
from datetime import timedelta

import pytest

from app.auth import passwords, second_factor, throttle
from app.core.errors import UnprocessableError

# ------------------------------------------------------------------- passwords


@pytest.mark.parametrize(
    ("password", "role", "problem"),
    [
        ("short", "student", "password_too_short"),
        ("eight ch", "student", None),
        ("eleven char", "admin", "password_too_short"),
        ("twelve chars", "developer", None),
        ("qwerty123", "student", "password_too_common"),
        ("Password1!", "student", "password_too_common"),
        ("easymusic123", "teacher", "password_too_common"),
        ("anna@example.com", "student", "password_like_email"),
        ("anna2024!", "student", "password_like_email"),
        ("x" * 129, "student", "password_too_long"),
    ],
)
def test_what_a_password_may_be(password: str, role: str, problem: str | None) -> None:
    assert passwords.problem_with(password, role=role, email="anna@example.com") == problem


def test_a_refusal_says_how_long_a_password_of_this_account_must_be() -> None:
    with pytest.raises(UnprocessableError) as refused:
        passwords.require_good("short one", role="root", email="root@example.com")
    assert refused.value.code == "password_too_short"
    assert refused.value.details == {"min_length": passwords.STAFF_MIN_LENGTH}


# -------------------------------------------------------------------- throttle


def test_the_first_wrong_passwords_cost_nothing_then_each_doubles_the_wait() -> None:
    assert [throttle.wait_for(n) for n in range(5)] == [timedelta(0)] * 5
    assert throttle.wait_for(5) == timedelta(minutes=1)
    assert throttle.wait_for(6) == timedelta(minutes=2)
    assert throttle.wait_for(8) == timedelta(minutes=8)
    assert throttle.wait_for(40) == throttle.MAX_WAIT


# --------------------------------------------------------------- second factor


def test_the_codes_are_those_of_rfc_6238() -> None:
    # The test secret of the RFC ("12345678901234567890"), at the times it gives.
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    for moment, expected in ((59, "287082"), (1111111109, "081804"), (2000000000, "279037")):
        assert second_factor.code_at(secret, second_factor.step_of(moment)) == expected


def test_a_code_is_taken_a_step_early_or_late_and_not_beyond() -> None:
    secret = second_factor.new_secret()
    now = 1_800_000_000.0
    step = second_factor.step_of(now)
    for offset in (-1, 0, 1):
        code = second_factor.code_at(secret, step + offset)
        assert second_factor.matching_step(secret, code, now) == step + offset
    assert second_factor.matching_step(secret, second_factor.code_at(secret, step + 2), now) is None
    assert second_factor.matching_step(secret, "abcdef", now) is None
    # Spaces, as people type them from the phone, do not matter.
    code = second_factor.code_at(secret, step)
    assert second_factor.matching_step(secret, f"{code[:3]} {code[3:]}", now) == step


def test_the_address_for_an_authenticator_names_the_product_and_the_account() -> None:
    uri = second_factor.provisioning_uri("ABC", "anna@example.com", "EasyMusic")
    assert uri.startswith("otpauth://totp/EasyMusic%3Aanna%40example.com?")
    assert "secret=ABC" in uri and "issuer=EasyMusic" in uri


def test_recovery_codes_are_different_and_hashed_regardless_of_how_they_are_typed() -> None:
    codes = second_factor.new_recovery_codes()
    assert len(set(codes)) == second_factor.RECOVERY_CODES
    assert second_factor.hash_recovery_code(codes[0]) == second_factor.hash_recovery_code(
        f"  {codes[0].upper()} "
    )


def test_the_seal_opens_with_its_key_only_and_shows_any_change() -> None:
    sealed = second_factor.seal("JBSWY3DPEHPK3PXP", "key of the installation")
    assert "JBSWY3DPEHPK3PXP" not in sealed
    assert second_factor.unseal(sealed, "key of the installation") == "JBSWY3DPEHPK3PXP"
    with pytest.raises(second_factor.SealError):
        second_factor.unseal(sealed, "another key")
    tampered = sealed[:30] + ("A" if sealed[30] != "A" else "B") + sealed[31:]
    with pytest.raises(second_factor.SealError):
        second_factor.unseal(tampered, "key of the installation")
    # Each seal is new: the same secret does not look the same twice.
    assert second_factor.seal("JBSWY3DPEHPK3PXP", "k") != second_factor.seal(
        "JBSWY3DPEHPK3PXP", "k"
    )


def test_the_code_is_hmac_sha1_truncated_as_authenticators_expect() -> None:
    secret = second_factor.new_secret()
    key = second_factor._key(secret)
    digest = hmac.new(key, struct.pack(">Q", 7), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 10**6
    assert second_factor.code_at(secret, 7) == str(number).zfill(6)
