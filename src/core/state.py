from dataclasses import dataclass
from typing import Dict


@dataclass
class AccountState:
    balance: float = 0.0
    nonce: int = 0


class State:
    """Account-based state model (similar to Ethereum)."""

    def __init__(self) -> None:
        self.accounts: Dict[str, AccountState] = {}

    # ------------------------------------------------------------------
    # Read helpers
    # ------------------------------------------------------------------

    def get_balance(self, address: str) -> float:
        return self.accounts.get(address, AccountState()).balance

    def get_nonce(self, address: str) -> int:
        return self.accounts.get(address, AccountState()).nonce

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def apply_transaction(self, tx) -> bool:
        """
        Apply a transaction to the state.
        Returns True on success, False if the transaction is invalid
        given the current state (insufficient balance, wrong nonce).
        """
        if tx.sender != "COINBASE":
            sender = self.accounts.get(tx.sender, AccountState())
            if sender.balance < tx.amount:
                return False
            if sender.nonce != tx.nonce:
                return False
            sender.balance -= tx.amount
            sender.nonce += 1
            self.accounts[tx.sender] = sender

        receiver = self.accounts.get(tx.receiver, AccountState())
        receiver.balance += tx.amount
        self.accounts[tx.receiver] = receiver
        return True

    # ------------------------------------------------------------------
    # Serialisation / copy
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            addr: {"balance": acc.balance, "nonce": acc.nonce}
            for addr, acc in self.accounts.items()
        }

    def copy(self) -> "State":
        new_state = State()
        for addr, acc in self.accounts.items():
            new_state.accounts[addr] = AccountState(
                balance=acc.balance, nonce=acc.nonce
            )
        return new_state
