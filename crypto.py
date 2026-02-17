"""
symmetric encryption for data at rest.
AES-256-GCM with PBKDF2-derived keys — every file is independently
decryptable by anyone who knows the password.

wire format: salt(32) || nonce(12) || ciphertext || gcm_tag(16)
"""

import os
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SALT_LEN = 32
NONCE_LEN = 12
KEY_LEN = 32        # 256-bit
KDF_ITERATIONS = 600_000


def derive_key(password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
    """derive a 256-bit key from a password. returns (key, salt)."""
    if salt is None:
        salt = os.urandom(SALT_LEN)
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LEN,
        salt=salt,
        iterations=KDF_ITERATIONS,
    )
    return kdf.derive(password.encode()), salt


def encrypt_data(key: bytes, plaintext: bytes) -> bytes:
    """encrypt plaintext with a pre-derived key. returns nonce || ciphertext+tag."""
    nonce = os.urandom(NONCE_LEN)
    aesgcm = AESGCM(key)
    ct = aesgcm.encrypt(nonce, plaintext, None)
    return nonce + ct


def decrypt_data(key: bytes, blob: bytes) -> bytes:
    """decrypt a nonce || ciphertext+tag blob with a pre-derived key."""
    nonce = blob[:NONCE_LEN]
    ct = blob[NONCE_LEN:]
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ct, None)


def encrypt_with_password(password: str, plaintext: bytes) -> bytes:
    """full encrypt: derive key + encrypt. returns salt || nonce || ciphertext+tag."""
    key, salt = derive_key(password)
    return salt + encrypt_data(key, plaintext)


def decrypt_with_password(password: str, blob: bytes) -> bytes:
    """full decrypt: extract salt, derive key, decrypt."""
    salt = blob[:SALT_LEN]
    key, _ = derive_key(password, salt)
    return decrypt_data(key, blob[SALT_LEN:])
