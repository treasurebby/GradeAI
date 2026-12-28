"""Agent identity: Ed25519 key pairs, canonical JSON, and signed message envelopes.

A message is {"body": {"sender", "task_id", "payload", "nonce"}, "signature"}.
The signature covers the canonical JSON of the whole body, so changing any
field (including the sender name) breaks it.
"""
import json
import secrets

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def canonical(obj) -> bytes:
    """One byte string per value: sorted keys, no spaces, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class Identity:
    """A private key that never leaves the agent, plus its public half."""

    def __init__(self, name: str):
        self.name = name
        self._key = Ed25519PrivateKey.generate()
        self.public_key = self._key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        ).hex()

    def message(self, task_id: str, payload, sender: str | None = None) -> dict:
        """Build and sign a message. `sender` defaults to our own name;
        attacks pass a different one to try impersonation."""
        body = {
            "sender": sender or self.name,
            "task_id": task_id,
            "payload": payload,
            "nonce": secrets.token_hex(16),
        }
        return {"body": body, "signature": self._key.sign(canonical(body)).hex()}


def verify(public_key_hex: str, message: dict) -> bool:
    """True only if `message` was signed by the key and is unchanged."""
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        key.verify(bytes.fromhex(message["signature"]), canonical(message["body"]))
        return True
    except (InvalidSignature, ValueError, KeyError, TypeError):
        return False
