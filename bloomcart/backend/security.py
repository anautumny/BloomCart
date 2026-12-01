"""Server-only password hashing for SQLite and the classroom profile mirror."""
from hashlib import pbkdf2_hmac
import hmac
import secrets

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    iterations = 600_000
    digest = pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"{iterations}$" + salt.hex() + "$" + digest.hex()


def verify_password(password: str, encoded: str) -> bool:
    try:
        iterations, salt, expected = encoded.split("$")
        actual = pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


DUMMY_HASH = "600000$" + "00" * 16 + "$" + "00" * 32
