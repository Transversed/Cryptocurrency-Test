import json
import time
from dataclasses import dataclass, asdict
from typing import Optional

from src.crypto.hash import sha256
from src.crypto.signatures import sign, verify
from src.crypto.keys import get_public_key_from_private, derive_address


@dataclass
class Transaction:
    sender: str       # address or "COINBASE"
    receiver: str     # address
    amount: float
    nonce: int        # prevents replay attacks
    timestamp: float
    public_key: str   # sender's public key (needed for signature verification)
    signature: str = ""
    tx_id: str = ""

    # ------------------------------------------------------------------
    # Hashing / signing
    # ------------------------------------------------------------------

    def _payload(self) -> str:
        """Canonical payload used for the transaction ID and signing."""
        data = {
            "sender": self.sender,
            "receiver": self.receiver,
            "amount": self.amount,
            "nonce": self.nonce,
            "timestamp": self.timestamp,
        }
        return json.dumps(data, sort_keys=True, separators=(",", ":"))

    def compute_id(self) -> str:
        return sha256(self._payload())

    def sign_transaction(self, private_key_hex: str) -> None:
        """Compute tx_id and sign it with the private key."""
        self.tx_id = self.compute_id()
        self.signature = sign(private_key_hex, self.tx_id)

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def is_valid(self) -> bool:
        if self.sender == "COINBASE":
            return bool(self.tx_id)

        if not self.tx_id or not self.signature or not self.public_key:
            return False

        # Re-derive address from public key and check it matches sender
        expected_address = derive_address(self.public_key)
        if expected_address != self.sender:
            return False

        # Check tx_id integrity
        if self.compute_id() != self.tx_id:
            return False

        # Verify signature
        return verify(self.public_key, self.tx_id, self.signature)

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Transaction":
        return cls(**d)

    # ------------------------------------------------------------------
    # Factory helpers
    # ------------------------------------------------------------------

    @classmethod
    def create(
        cls,
        private_key_hex: str,
        receiver: str,
        amount: float,
        nonce: int,
    ) -> "Transaction":
        """High-level factory: build and sign a transaction in one call."""
        public_key = get_public_key_from_private(private_key_hex)
        sender = derive_address(public_key)
        tx = cls(
            sender=sender,
            receiver=receiver,
            amount=amount,
            nonce=nonce,
            timestamp=time.time(),
            public_key=public_key,
        )
        tx.sign_transaction(private_key_hex)
        return tx

    @classmethod
    def create_coinbase(cls, receiver: str, amount: float) -> "Transaction":
        """Create a coinbase (mining reward) transaction."""
        tx = cls(
            sender="COINBASE",
            receiver=receiver,
            amount=amount,
            nonce=0,
            timestamp=time.time(),
            public_key="",
            signature="COINBASE",
        )
        tx.tx_id = tx.compute_id()
        return tx
