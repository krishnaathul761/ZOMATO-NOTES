# -*- coding: utf-8 -*-
"""
auth_utils.py -- Cryptographic Password Hashing and Verification
================================================================
Uses bcrypt to hash passwords with salt and verify credentials.
Includes backward-compatibility fallback for legacy plaintext demo passwords.
"""

import bcrypt


def hash_password(password: str) -> str:
    """Hash a plaintext password with a random salt using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plaintext password against a stored hash.
    Supports backward-compatibility for legacy unhashed demo passwords.
    """
    if not plain_password or not hashed_password:
        return False

    # Backward compatibility for legacy plaintext records
    if not (hashed_password.startswith("$2b$") or hashed_password.startswith("$2a$")):
        return plain_password == hashed_password

    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except Exception:
        return False
