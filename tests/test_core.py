"""
Tests for the core module: transaction, block, chain, validation, mempool.
"""

import time
import pytest
from src.crypto.keys import generate_keypair
from src.core.transaction import Transaction
from src.core.block import Block, BlockHeader
from src.core.chain import Blockchain, BLOCK_REWARD
from src.core.state import State
from src.core.mempool import Mempool
from src.core.validation import (
    validate_transaction,
    validate_block,
    validate_chain,
    check_proof_of_work,
)


# ----------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------

def make_funded_chain():
    """Return a blockchain with one mined block so addresses have funds."""
    bc = Blockchain()
    _, _, miner_addr = generate_keypair()
    block = bc.mine_block([], miner_addr)
    bc.add_block(block)
    return bc, miner_addr


# ----------------------------------------------------------------
# Transaction tests
# ----------------------------------------------------------------

class TestTransaction:
    def setup_method(self):
        self.priv, self.pub, self.addr = generate_keypair()
        _, _, self.receiver = generate_keypair()

    def test_create_and_validate(self):
        tx = Transaction.create(self.priv, self.receiver, 10.0, nonce=0)
        assert tx.is_valid() is True

    def test_tx_id_matches_computed(self):
        tx = Transaction.create(self.priv, self.receiver, 5.0, nonce=0)
        assert tx.tx_id == tx.compute_id()

    def test_tampered_amount_fails(self):
        tx = Transaction.create(self.priv, self.receiver, 5.0, nonce=0)
        tx.amount = 1000.0  # tamper
        assert tx.is_valid() is False

    def test_tampered_receiver_fails(self):
        tx = Transaction.create(self.priv, self.receiver, 5.0, nonce=0)
        tx.receiver = "CCdeadbeef" * 4
        assert tx.is_valid() is False

    def test_sender_matches_public_key(self):
        tx = Transaction.create(self.priv, self.receiver, 1.0, nonce=0)
        assert tx.sender == self.addr

    def test_coinbase_is_valid(self):
        tx = Transaction.create_coinbase(self.addr, BLOCK_REWARD)
        assert tx.is_valid() is True

    def test_serialisation_roundtrip(self):
        tx = Transaction.create(self.priv, self.receiver, 7.0, nonce=0)
        restored = Transaction.from_dict(tx.to_dict())
        assert restored.tx_id == tx.tx_id
        assert restored.is_valid() is True


# ----------------------------------------------------------------
# Block tests
# ----------------------------------------------------------------

class TestBlock:
    def test_merkle_root_empty(self):
        header = BlockHeader(0, "0" * 64, "", time.time(), 1, 0)
        block = Block(header=header, transactions=[])
        assert block.compute_merkle_root() != ""

    def test_merkle_root_changes_with_tx(self):
        header = BlockHeader(0, "0" * 64, "", time.time(), 1, 0)
        _, _, addr = generate_keypair()
        cb = Transaction.create_coinbase(addr, 50)
        b1 = Block(header=header, transactions=[])
        b2 = Block(header=header, transactions=[cb])
        assert b1.compute_merkle_root() != b2.compute_merkle_root()

    def test_serialisation_roundtrip(self):
        bc = Blockchain()
        _, _, addr = generate_keypair()
        block = bc.mine_block([], addr)
        restored = Block.from_dict(block.to_dict())
        assert restored.hash == block.hash
        assert restored.header.index == block.header.index


# ----------------------------------------------------------------
# Chain tests
# ----------------------------------------------------------------

class TestChain:
    def test_genesis_block_exists(self):
        bc = Blockchain()
        assert len(bc.chain) == 1
        assert bc.chain[0].header.index == 0

    def test_mine_and_add_block(self):
        bc = Blockchain()
        _, _, addr = generate_keypair()
        block = bc.mine_block([], addr)
        assert bc.add_block(block) is True
        assert bc.height == 1

    def test_miner_receives_reward(self):
        bc = Blockchain()
        _, _, addr = generate_keypair()
        block = bc.mine_block([], addr)
        bc.add_block(block)
        assert bc.state.get_balance(addr) == BLOCK_REWARD

    def test_reject_duplicate_block(self):
        bc = Blockchain()
        _, _, addr = generate_keypair()
        block = bc.mine_block([], addr)
        bc.add_block(block)
        assert bc.add_block(block) is False  # already added (wrong prev hash)

    def test_reject_block_with_wrong_previous_hash(self):
        bc = Blockchain()
        _, _, addr = generate_keypair()
        block = bc.mine_block([], addr)
        block.header.previous_hash = "0" * 64  # wrong
        block.hash = block.header.compute_hash()
        assert bc.add_block(block) is False

    def test_transaction_in_block(self):
        bc, miner_addr = make_funded_chain()
        priv, _, _ = generate_keypair()
        from src.crypto.keys import derive_address, get_public_key_from_private
        # Fund a second address by mining a block with miner as receiver
        _, _, recv = generate_keypair()
        # Create a transaction from miner → recv
        miner_priv, miner_pub, _ = generate_keypair()
        # We need a new chain where we know the private key
        bc2 = Blockchain()
        miner_priv, miner_pub, miner_addr2 = generate_keypair()
        b1 = bc2.mine_block([], miner_addr2)
        bc2.add_block(b1)

        _, _, recv_addr = generate_keypair()
        nonce = bc2.state.get_nonce(miner_addr2)
        tx = Transaction.create(miner_priv, recv_addr, 10.0, nonce)
        b2 = bc2.mine_block([tx], miner_addr2)
        assert bc2.add_block(b2) is True
        assert bc2.state.get_balance(recv_addr) == 10.0

    def test_replace_chain_longer(self):
        bc1 = Blockchain()
        bc2 = Blockchain()
        _, _, addr = generate_keypair()
        for _ in range(2):
            b = bc2.mine_block([], addr)
            bc2.add_block(b)
        assert bc1.replace_chain(bc2.chain) is True
        assert bc1.height == 2

    def test_replace_chain_shorter_rejected(self):
        bc1 = Blockchain()
        bc2 = Blockchain()
        _, _, addr = generate_keypair()
        b = bc1.mine_block([], addr)
        bc1.add_block(b)
        # bc2 has only genesis — shorter
        assert bc1.replace_chain(bc2.chain) is False


# ----------------------------------------------------------------
# Validation tests
# ----------------------------------------------------------------

class TestValidation:
    def test_check_proof_of_work(self):
        assert check_proof_of_work("000abc", 3) is True
        assert check_proof_of_work("001abc", 3) is False
        assert check_proof_of_work("", 0) is True

    def test_validate_transaction_insufficient_funds(self):
        state = State()
        priv, _, _ = generate_keypair()
        _, _, recv = generate_keypair()
        tx = Transaction.create(priv, recv, 100.0, nonce=0)
        assert validate_transaction(tx, state) is False

    def test_validate_transaction_valid(self):
        bc, miner_addr = make_funded_chain()
        # find miner's private key — we need to create a funded known key
        bc2 = Blockchain()
        priv, _, addr = generate_keypair()
        # mine reward to addr
        cb = Transaction.create_coinbase(addr, BLOCK_REWARD)
        # We can't mine directly to addr without mining — use chain
        b = bc2.mine_block([], addr)
        bc2.add_block(b)
        _, _, recv = generate_keypair()
        tx = Transaction.create(priv, recv, 10.0, nonce=0)
        assert validate_transaction(tx, bc2.state) is True

    def test_validate_chain_valid(self):
        bc = Blockchain()
        _, _, addr = generate_keypair()
        for _ in range(3):
            b = bc.mine_block([], addr)
            bc.add_block(b)
        assert validate_chain(bc.chain) is True

    def test_validate_chain_tampered_hash(self):
        bc = Blockchain()
        _, _, addr = generate_keypair()
        b = bc.mine_block([], addr)
        bc.add_block(b)
        # Tamper
        bc.chain[1].hash = "0" * 64
        assert validate_chain(bc.chain) is False


# ----------------------------------------------------------------
# Mempool tests
# ----------------------------------------------------------------

class TestMempool:
    def test_add_valid_transaction(self):
        bc = Blockchain()
        priv, _, addr = generate_keypair()
        b = bc.mine_block([], addr)
        bc.add_block(b)
        _, _, recv = generate_keypair()
        tx = Transaction.create(priv, recv, 10.0, nonce=0)
        mp = Mempool()
        assert mp.add_transaction(tx, bc.state) is True

    def test_duplicate_rejected(self):
        bc = Blockchain()
        priv, _, addr = generate_keypair()
        b = bc.mine_block([], addr)
        bc.add_block(b)
        _, _, recv = generate_keypair()
        tx = Transaction.create(priv, recv, 10.0, nonce=0)
        mp = Mempool()
        mp.add_transaction(tx, bc.state)
        assert mp.add_transaction(tx, bc.state) is False

    def test_clear_included(self):
        bc = Blockchain()
        priv, _, addr = generate_keypair()
        b1 = bc.mine_block([], addr)
        bc.add_block(b1)
        _, _, recv = generate_keypair()
        tx = Transaction.create(priv, recv, 5.0, nonce=0)
        mp = Mempool()
        mp.add_transaction(tx, bc.state)
        assert len(mp.transactions) == 1
        b2 = bc.mine_block([tx], addr)
        bc.add_block(b2)
        mp.clear_included(b2)
        assert len(mp.transactions) == 0
