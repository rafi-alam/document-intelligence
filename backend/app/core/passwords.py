"""Password hashing with scrypt, which is slow and needs memory, so guessing is expensive."""

import base64
import hashlib
import hmac
import os
from threading import BoundedSemaphore

# One of the settings that OWASP recommends. Takes 32 MB and about a fifth of a second.
_COST, _BLOCK_SIZE, _PARALLELISM = 2**15, 8, 3
_KEY_BYTES = 32
# Keeps many sign-ins at once from using up the memory.
_slots = BoundedSemaphore(4)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    key = _derive(password, salt, _COST, _BLOCK_SIZE, _PARALLELISM)
    parts = ("scrypt", _COST, _BLOCK_SIZE, _PARALLELISM, _encode(salt), _encode(key))
    return "$".join(map(str, parts))


def verify_password(password: str, stored: str) -> bool:
    """The stored hash names its own settings, so these can be raised later."""
    _, cost, block_size, parallelism, salt, key = stored.split("$")
    derived = _derive(password, _decode(salt), int(cost), int(block_size), int(parallelism))
    return hmac.compare_digest(derived, _decode(key))


def _derive(password: str, salt: bytes, cost: int, block_size: int, parallelism: int) -> bytes:
    with _slots:
        return hashlib.scrypt(
            password.encode("utf-8", "surrogatepass"),
            salt=salt,
            n=cost,
            r=block_size,
            p=parallelism,
            maxmem=2 * 128 * cost * block_size,
            dklen=_KEY_BYTES,
        )


def _encode(value: bytes) -> str:
    return base64.b64encode(value).decode()


def _decode(value: str) -> bytes:
    return base64.b64decode(value)
