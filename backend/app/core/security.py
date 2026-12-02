"""Password hashing, password generation/policy, identifiers and JWT handling."""

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import BadRequest, Unauthorized

# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------

_hasher = PasswordHasher()  # argon2id with library defaults
# Used to spend the same time on unknown identifiers as on wrong passwords.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def burn_verify_time(password: str) -> None:
    verify_password(_DUMMY_HASH, password)


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


_CONSONANTS = "bdfgklmnprstvz"
_VOWELS = "aeiou"


def generate_password() -> str:
    """Human-readable strong password, e.g. 'bafoki-rumelo-4821' (~50 bits of entropy)."""

    def word() -> str:
        return "".join(secrets.choice(_CONSONANTS) + secrets.choice(_VOWELS) for _ in range(3))

    return f"{word()}-{word()}-{secrets.randbelow(10_000):04d}"


MIN_PASSWORD_LENGTH = 8

# Small local denylist of the most common passwords that still pass the character rules.
_COMMON_PASSWORDS = frozenset(
    {
        "password1",
        "password123",
        "passw0rd",
        "qwerty123",
        "qwerty12",
        "1q2w3e4r",
        "1qaz2wsx",
        "abc12345",
        "abcd1234",
        "a1234567",
        "12345678a",
        "123456789a",
        "admin123",
        "admin1234",
        "parol123",
        "parol1234",
        "uzbekistan1",
        "toshkent1",
        "tashkent1",
        "iloveyou1",
        "welcome1",
        "letmein1",
        "q1w2e3r4",
        "zaq12wsx",
    }
)


def validate_password_policy(
    password: str,
    *,
    username: str | None = None,
    phone: str | None = None,
) -> None:
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append("too_short")
    if len(password) > 128:
        problems.append("too_long")
    if not re.search(r"[A-Za-z]", password):
        problems.append("no_letter")
    if not re.search(r"\d", password):
        problems.append("no_digit")
    lowered = password.lower()
    if (username and lowered == username.lower()) or (phone and password == phone):
        problems.append("equals_login")
    if lowered in _COMMON_PASSWORDS:
        problems.append("too_common")
    if problems:
        raise BadRequest(
            "PASSWORD_TOO_WEAK",
            "Password does not meet the policy",
            details={"problems": problems, "min_length": MIN_PASSWORD_LENGTH},
        )


# ---------------------------------------------------------------------------
# Login identifiers
# ---------------------------------------------------------------------------

PHONE_RE = re.compile(r"^\+998\d{9}$")
USERNAME_RE = re.compile(r"^[a-z][a-z0-9._]{2,31}$")


def normalize_phone(raw: str) -> str | None:
    """Normalize Uzbek phone numbers to +998XXXXXXXXX. Returns None if not a valid phone."""
    digits = re.sub(r"[\s\-()]", "", raw)
    if digits.startswith("+"):
        candidate = digits
    elif digits.startswith("998") and len(digits) == 12:
        candidate = "+" + digits
    elif len(digits) == 9 and digits.isdigit():
        candidate = "+998" + digits
    else:
        candidate = digits
    return candidate if PHONE_RE.match(candidate) else None


def looks_like_phone(identifier: str) -> bool:
    stripped = identifier.strip()
    return stripped.startswith("+") or stripped[:1].isdigit()


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------


class TokenType(StrEnum):
    ACCESS = "access"
    REFRESH = "refresh"
    PASSWORD_CHANGE = "password_change"  # noqa: S105 - token type, not a secret


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    jti: uuid.UUID
    type: TokenType
    version: int
    expires_at: datetime
    family_id: uuid.UUID | None = None


def create_token(
    *,
    user_id: uuid.UUID,
    token_type: TokenType,
    version: int,
    ttl: timedelta,
    jti: uuid.UUID | None = None,
    family_id: uuid.UUID | None = None,
) -> tuple[str, TokenClaims]:
    settings = get_settings()
    now = datetime.now(UTC)
    claims = TokenClaims(
        user_id=user_id,
        jti=jti or uuid.uuid4(),
        type=token_type,
        version=version,
        expires_at=now + ttl,
        family_id=family_id,
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "jti": str(claims.jti),
        "type": token_type.value,
        "ver": version,
        "iat": now,
        "exp": claims.expires_at,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    if family_id is not None:
        payload["fam"] = str(family_id)
    token = jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    return token, claims


def decode_token(token: str, allowed: set[TokenType]) -> TokenClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["sub", "jti", "type", "ver", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("TOKEN_EXPIRED", "Token has expired") from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized("TOKEN_INVALID", "Token is invalid") from exc

    try:
        token_type = TokenType(payload["type"])
        claims = TokenClaims(
            user_id=uuid.UUID(payload["sub"]),
            jti=uuid.UUID(payload["jti"]),
            type=token_type,
            version=int(payload["ver"]),
            expires_at=datetime.fromtimestamp(payload["exp"], UTC),
            family_id=uuid.UUID(payload["fam"]) if "fam" in payload else None,
        )
    except (ValueError, KeyError) as exc:
        raise Unauthorized("TOKEN_INVALID", "Token is invalid") from exc

    if claims.type not in allowed:
        raise Unauthorized("TOKEN_INVALID", "Wrong token type")
    return claims
