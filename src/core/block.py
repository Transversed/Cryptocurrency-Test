import json
from dataclasses import dataclass, asdict
from typing import List

from src.crypto.hash import sha256
from src.core.transaction import Transaction


@dataclass
class BlockHeader:
    index: int
    previous_hash: str
    merkle_root: str
    timestamp: float
    difficulty: int
    nonce: int

    def to_dict(self) -> dict:
        return asdict(self)

    def compute_hash(self) -> str:
        return sha256(json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")))


@dataclass
class Block:
    header: BlockHeader
    transactions: List[Transaction]
    hash: str = ""

    def __post_init__(self) -> None:
        if not self.hash:
            self.hash = self.header.compute_hash()

    # ------------------------------------------------------------------
    # Merkle root
    # ------------------------------------------------------------------

    def compute_merkle_root(self) -> str:
        """Simplified binary Merkle tree over transaction IDs."""
        if not self.transactions:
            return sha256("empty")

        ids = [tx.tx_id for tx in self.transactions]

        while len(ids) > 1:
            if len(ids) % 2 != 0:
                ids.append(ids[-1])  # duplicate last element
            ids = [sha256(ids[i] + ids[i + 1]) for i in range(0, len(ids), 2)]

        return ids[0]

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "header": self.header.to_dict(),
            "transactions": [tx.to_dict() for tx in self.transactions],
            "hash": self.hash,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Block":
        header = BlockHeader(**d["header"])
        transactions = [Transaction.from_dict(tx) for tx in d["transactions"]]
        return cls(header=header, transactions=transactions, hash=d["hash"])
