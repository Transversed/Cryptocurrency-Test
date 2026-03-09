from __future__ import annotations
from typing import TYPE_CHECKING

from src.core.block import Block
from src.core.state import State

if TYPE_CHECKING:
    from src.core.transaction import Transaction
    from src.core.chain import Blockchain


def validate_transaction(tx: "Transaction", state: State) -> bool:
    """Validate a transaction against the current state."""
    if not tx.is_valid():
        return False

    if tx.sender == "COINBASE":
        return True

    if state.get_balance(tx.sender) < tx.amount:
        return False

    if state.get_nonce(tx.sender) != tx.nonce:
        return False

    return True


def validate_block(block: Block, previous_block: Block, state: State) -> bool:
    """
    Full validation of a single block:
    - hash integrity
    - proof-of-work
    - linkage to previous block
    - merkle root
    - all transactions valid
    """
    # 1. Hash integrity
    computed_hash = block.header.compute_hash()
    if computed_hash != block.hash:
        return False

    # 2. Proof-of-work
    if not check_proof_of_work(block.hash, block.header.difficulty):
        return False

    # 3. Link to previous block
    if block.header.previous_hash != previous_block.hash:
        return False

    # 4. Index continuity
    if block.header.index != previous_block.header.index + 1:
        return False

    # 5. Merkle root
    computed_merkle = block.compute_merkle_root()
    if computed_merkle != block.header.merkle_root:
        return False

    # 6. Validate each transaction sequentially (applying state as we go)
    temp_state = state.copy()
    for tx in block.transactions:
        if not validate_transaction(tx, temp_state):
            return False
        temp_state.apply_transaction(tx)

    return True


def validate_chain(chain: list[Block]) -> bool:
    """
    Validate an entire chain (used when receiving a chain from a peer).
    Checks hash integrity, PoW, and block linkage for every block.
    """
    if not chain:
        return False

    for i in range(1, len(chain)):
        block = chain[i]
        previous_block = chain[i - 1]

        if block.header.compute_hash() != block.hash:
            return False

        if block.header.previous_hash != previous_block.hash:
            return False

        if not check_proof_of_work(block.hash, block.header.difficulty):
            return False

    return True


def check_proof_of_work(hash_value: str, difficulty: int) -> bool:
    """Check whether the hash satisfies the PoW difficulty (leading zeros)."""
    return hash_value.startswith("0" * difficulty)
