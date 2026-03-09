"""
Tests for the crypto module: hash, key generation, and signatures.
"""

import pytest
from src.crypto.hash import sha256, hash_dict
from src.crypto.keys import generate_keypair, derive_address, get_public_key_from_private
from src.crypto.signatures import sign, verify


# ----------------------------------------------------------------
# Hash tests
# ----------------------------------------------------------------

class TestHash:
    def test_sha256_returns_hex_string(self):
        h = sha256("hello")
        assert isinstance(h, str)
        assert len(h) == 64

    def test_sha256_deterministic(self):
        assert sha256("abc") == sha256("abc")

    def test_sha256_different_inputs(self):
        assert sha256("foo") != sha256("bar")

    def test_hash_dict_deterministic(self):
        d = {"b": 2, "a": 1}
        assert hash_dict(d) == hash_dict({"a": 1, "b": 2})

    def test_hash_dict_different_dicts(self):
        assert hash_dict({"a": 1}) != hash_dict({"a": 2})


# ----------------------------------------------------------------
# Key generation tests
# ----------------------------------------------------------------

class TestKeys:
    def test_generate_keypair_returns_three_strings(self):
        priv, pub, addr = generate_keypair()
        assert isinstance(priv, str)
        assert isinstance(pub, str)
        assert isinstance(addr, str)

    def test_private_key_length(self):
        priv, _, _ = generate_keypair()
        assert len(priv) == 64  # 32 bytes = 64 hex chars

    def test_address_prefix(self):
        _, _, addr = generate_keypair()
        assert addr.startswith("CC")

    def test_address_length(self):
        _, _, addr = generate_keypair()
        # "CC" + 40 hex chars (RIPEMD-160 = 20 bytes)
        assert len(addr) == 42

    def test_keypairs_are_unique(self):
        priv1, pub1, addr1 = generate_keypair()
        priv2, pub2, addr2 = generate_keypair()
        assert priv1 != priv2
        assert pub1 != pub2
        assert addr1 != addr2

    def test_derive_address_deterministic(self):
        _, pub, addr = generate_keypair()
        assert derive_address(pub) == addr

    def test_get_public_key_from_private(self):
        priv, pub, _ = generate_keypair()
        assert get_public_key_from_private(priv) == pub


# ----------------------------------------------------------------
# Signature tests
# ----------------------------------------------------------------

class TestSignatures:
    def setup_method(self):
        self.priv, self.pub, self.addr = generate_keypair()

    def test_sign_returns_hex_string(self):
        sig = sign(self.priv, "hello")
        assert isinstance(sig, str)

    def test_valid_signature(self):
        msg = "test message"
        sig = sign(self.priv, msg)
        assert verify(self.pub, msg, sig) is True

    def test_wrong_message_fails(self):
        sig = sign(self.priv, "original")
        assert verify(self.pub, "tampered", sig) is False

    def test_wrong_key_fails(self):
        _, other_pub, _ = generate_keypair()
        sig = sign(self.priv, "message")
        assert verify(other_pub, "message", sig) is False

    def test_invalid_signature_hex_fails(self):
        assert verify(self.pub, "message", "deadbeef" * 8) is False

    def test_signature_unique_per_key(self):
        priv2, pub2, _ = generate_keypair()
        msg = "same message"
        sig1 = sign(self.priv, msg)
        sig2 = sign(priv2, msg)
        # Both should verify with respective keys
        assert verify(self.pub, msg, sig1) is True
        assert verify(pub2, msg, sig2) is True
        # Cross-verify should fail
        assert verify(pub2, msg, sig1) is False
