"""Password hashing with Argon2id.

OWASP's 19 MiB / 2 passes / 1 lane setting. The free host has 512 MB, so at most
two hashes run at once: a burst of logins waits instead of exhausting the memory.
"""

import os
from threading import BoundedSemaphore

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

_slots = BoundedSemaphore(2)


def hash_password(password: str) -> str:
    """A self-describing hash ("$argon2id$v=19$m=...") with its own random salt."""
    kdf = Argon2id(salt=os.urandom(16), length=32, iterations=2, lanes=1, memory_cost=19 * 1024)
    with _slots:
        return kdf.derive_phc_encoded(password.encode())


# Checked when there is no such user (or no password set), so that the time taken
# doesn't tell an outsider which usernames exist.
_NOBODY = hash_password(os.urandom(16).hex())


def verify_password(password: str, stored: str | None) -> bool:
    with _slots:
        try:
            Argon2id.verify_phc_encoded(password.encode(), stored or _NOBODY)
        except InvalidKey:
            return False
    return stored is not None
