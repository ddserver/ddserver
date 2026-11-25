# SPDX-License-Identifier: AGPL-3.0-or-later
"""
ALTCHA: a proof of work against bots on the public forms.

The browser gets a challenge, computes for a moment to solve it, and sends the
solution with the form. Checking it is cheap. The `altcha` library implements both
sides of the protocol. This module only chooses the parameters and the keys.

Deterministic mode, as ALTCHA recommends for forms: the server picks a random counter
between 5000 and 10000, and gives the browser the first bytes of the key which belongs
to it (PBKDF2/SHA-256 of a random nonce and the counter). The browser tries counters
from 0 until it finds that key, which takes a predictable time. The key is also signed,
so checking a solution needs no PBKDF2 on the server.

Nothing is stored: a solution can be sent again until its challenge expires.
"""

import hashlib
import hmac
import secrets
import time

import altcha

ALGORITHM = "PBKDF2/SHA-256"
# PBKDF2 iterations per attempt of the browser.
COST = 5_000
COUNTER_MIN = 5_000
COUNTER_MAX = 10_000
EXPIRY_SECONDS = 5 * 60

# The form field of the widget.
FIELD = "altcha"


def create_challenge(secret_key: str) -> dict:
    """Return a new challenge as the widget expects it in JSON:
    `{"parameters": {...}, "signature": "..."}`.
    """
    challenge = altcha.create_challenge(
        algorithm=ALGORITHM,
        cost=COST,
        counter=COUNTER_MIN + secrets.randbelow(COUNTER_MAX - COUNTER_MIN + 1),
        expires_at=int(time.time()) + EXPIRY_SECONDS,
        hmac_secret=_key(secret_key, b"challenge"),
        hmac_key_secret=_key(secret_key, b"key"),
    )

    return challenge.to_dict()


def verify(secret_key: str, payload: str) -> bool:
    """Return whether `payload`, as sent by the widget, solves one of our challenges,
    which has not expired yet.
    """
    try:
        result = altcha.verify_solution(
            payload,
            _key(secret_key, b"challenge"),
            hmac_key_secret=_key(secret_key, b"key"),
        )
    except (ValueError, TypeError, KeyError, AttributeError):
        # The library catches broken payloads itself. This is for whatever it misses:
        # anything unexpected is no solution.
        return False

    return result.verified


def _key(secret_key: str, purpose: bytes) -> bytes:
    # Keys of their own, derived from `web.secret_key`: a signature made here is of no
    # use anywhere else, e.g. for sessions or links in mails, and the two keys of the
    # library are different.
    return hmac.new(
        secret_key.encode(), b"ddserver captcha " + purpose, hashlib.sha256
    ).digest()
