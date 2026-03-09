import hashlib
import json


def sha256(data: str) -> str:
    """Compute SHA-256 hash of a string and return hex digest."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    """Compute SHA-256 hash of bytes and return hex digest."""
    return hashlib.sha256(data).hexdigest()


def hash_dict(d: dict) -> str:
    """Deterministically hash a dictionary (sorted keys)."""
    return sha256(json.dumps(d, sort_keys=True, separators=(",", ":")))
