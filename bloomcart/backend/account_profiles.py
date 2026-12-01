"""Canonical private account documents; authentication remains Firebase-owned."""
from datetime import datetime, timezone
import re
from bloomcart.domain.models import Identity
from bloomcart.backend.security import hash_password, verify_password
from bloomcart.domain.commerce import validate_username


def is_password_hash(value):
    if not isinstance(value, str):
        return False
    match = re.fullmatch(r"([0-9]{5,7})\$([0-9a-f]{32})\$([0-9a-f]{64})", value)
    return bool(match and 100_000 <= int(match[1]) <= 1_000_000)


def profile_document(identity: Identity, previous: dict, now: float, *, password=None, created_at=None):
    """Keep a salted PBKDF2 mirror for the classroom schema, never plaintext.

    Only call with a password after Firebase accepts it, or from trusted signup.
    The mirror is not Firebase's native scrypt hash and is never used to log in.
    """
    username = validate_username(identity.username) if identity.username else ""
    encoded = previous.get("password_hash", "")
    if password is not None and (not is_password_hash(encoded) or not verify_password(password, encoded)):
        encoded = hash_password(password)
    timestamp = datetime.fromtimestamp(now, timezone.utc)
    result = {"uid": str(identity.id), "name": identity.name, "email": identity.email.strip().casefold(),
        "username": username, "role": identity.role,
        "setup_complete": bool(previous.get("setup_complete", True)), "schema_version": 1,
        "created_at": previous.get("created_at") or datetime.fromtimestamp(created_at if created_at is not None else now, timezone.utc)}
    if is_password_hash(encoded):
        result.update(password_hash=encoded, password_hash_algorithm="pbkdf2_sha256")
    old_without_update = {key: value for key, value in previous.items() if key != "updated_at"}
    result["updated_at"] = previous.get("updated_at", timestamp) if result == old_without_update else timestamp
    return result
