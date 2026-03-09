import time
from typing import List

from src.core.block import Block, BlockHeader
from src.core.transaction import Transaction
from src.core.state import State
from src.crypto.hash import sha256

DIFFICULTY = 3       # leading zeros required (adjustable)
BLOCK_REWARD = 50.0  # coinbase reward per block


class Blockchain:
    """The main blockchain data structure."""

    def __init__(self) -> None:
        self.chain: List[Block] = []
        self.state: State = State()
        self._create_genesis_block()

    # ------------------------------------------------------------------
    # Genesis
    # ------------------------------------------------------------------

    def _create_genesis_block(self) -> None:
        header = BlockHeader(
            index=0,
            previous_hash="0" * 64,
            merkle_root=sha256("genesis"),
            timestamp=0.0,
            difficulty=DIFFICULTY,
            nonce=0,
        )
        genesis = Block(header=header, transactions=[])
        genesis.hash = header.compute_hash()
        self.chain.append(genesis)

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def last_block(self) -> Block:
        return self.chain[-1]

    @property
    def height(self) -> int:
        return len(self.chain) - 1  # genesis = 0

    # ------------------------------------------------------------------
    # Proof-of-Work
    # ------------------------------------------------------------------

    def _proof_of_work(self, header: BlockHeader) -> None:
        """Increment nonce until hash satisfies difficulty."""
        header.nonce = 0
        while not header.compute_hash().startswith("0" * header.difficulty):
            header.nonce += 1

    # ------------------------------------------------------------------
    # Mining
    # ------------------------------------------------------------------

    def mine_block(
        self, transactions: List[Transaction], miner_address: str
    ) -> Block:
        """
        Mine a new block containing the given transactions plus a coinbase.
        This is CPU-intensive (PoW).
        """
        coinbase = Transaction.create_coinbase(miner_address, BLOCK_REWARD)
        all_txs = [coinbase] + transactions

        header = BlockHeader(
            index=len(self.chain),
            previous_hash=self.last_block.hash,
            merkle_root="",
            timestamp=time.time(),
            difficulty=DIFFICULTY,
            nonce=0,
        )

        # Compute merkle root before PoW
        temp_block = Block(header=header, transactions=all_txs)
        header.merkle_root = temp_block.compute_merkle_root()

        # Solve PoW puzzle
        self._proof_of_work(header)

        block = Block(header=header, transactions=all_txs)
        block.hash = header.compute_hash()
        return block

    # ------------------------------------------------------------------
    # Adding blocks
    # ------------------------------------------------------------------

    def add_block(self, block: Block) -> bool:
        """Validate then append a block to the chain."""
        from src.core.validation import validate_block

        if not validate_block(block, self.last_block, self.state):
            return False

        # Apply state transitions
        for tx in block.transactions:
            self.state.apply_transaction(tx)

        self.chain.append(block)
        return True

    # ------------------------------------------------------------------
    # Chain replacement (longest chain rule)
    # ------------------------------------------------------------------

    def replace_chain(self, new_chain: List[Block]) -> bool:
        """
        Replace current chain with a longer valid chain received from a peer.
        Rebuilds state from scratch.
        """
        from src.core.validation import validate_chain

        if len(new_chain) <= len(self.chain):
            return False

        if not validate_chain(new_chain):
            return False

        # Rebuild state
        new_state = State()
        for block in new_chain[1:]:  # skip genesis
            for tx in block.transactions:
                new_state.apply_transaction(tx)

        self.chain = new_chain
        self.state = new_state
        return True

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {"chain": [block.to_dict() for block in self.chain]}

    @classmethod
    def from_dict(cls, d: dict) -> "Blockchain":
        bc = cls.__new__(cls)
        bc.chain = [Block.from_dict(b) for b in d["chain"]]
        bc.state = State()
        for block in bc.chain[1:]:
            for tx in block.transactions:
                bc.state.apply_transaction(tx)
        return bc
