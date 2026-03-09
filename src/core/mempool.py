from typing import Dict, List

from src.core.transaction import Transaction
from src.core.validation import validate_transaction


class Mempool:
    """Pool of unconfirmed transactions waiting to be mined."""

    def __init__(self) -> None:
        self.transactions: Dict[str, Transaction] = {}

    def add_transaction(self, tx: Transaction, state) -> bool:
        """
        Add a validated transaction to the pool.
        Returns False if already present or invalid.
        """
        if tx.tx_id in self.transactions:
            return False
        if not validate_transaction(tx, state):
            return False
        self.transactions[tx.tx_id] = tx
        return True

    def remove_transactions(self, tx_ids: List[str]) -> None:
        for tx_id in tx_ids:
            self.transactions.pop(tx_id, None)

    def clear_included(self, block) -> None:
        """Remove all transactions that were included in the given block."""
        tx_ids = [tx.tx_id for tx in block.transactions]
        self.remove_transactions(tx_ids)

    def get_transactions(self) -> List[Transaction]:
        return list(self.transactions.values())

    def to_dict(self) -> list:
        return [tx.to_dict() for tx in self.transactions.values()]
