"""
Tests for P2P network: message handling, chain synchronisation,
and integration via the FastAPI test client.
"""

import json
import pytest
import asyncio
from httpx import AsyncClient, ASGITransport

# We need separate node state for each test — reset module globals
import importlib


def fresh_node():
    """Import and return a fresh node module with clean state."""
    import src.p2p.node as node_mod
    # Reset state
    from src.core.chain import Blockchain
    from src.core.mempool import Mempool
    node_mod.blockchain = Blockchain()
    node_mod.mempool = Mempool()
    node_mod.peers.clear()
    node_mod.seen_messages.clear()
    node_mod.inbound_connections.clear()
    node_mod.outbound_connections.clear()
    node_mod.my_ws_url = "ws://localhost:9999/ws"
    return node_mod


# ----------------------------------------------------------------
# REST API integration tests
# ----------------------------------------------------------------

@pytest.mark.asyncio
async def test_root_endpoint():
    node = fresh_node()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        r = await client.get("/")
    assert r.status_code == 200
    data = r.json()
    assert "height" in data
    assert data["height"] == 0


@pytest.mark.asyncio
async def test_new_wallet():
    node = fresh_node()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        r = await client.post("/wallet/new")
    assert r.status_code == 200
    data = r.json()
    assert "private_key" in data
    assert "public_key" in data
    assert data["address"].startswith("CC")


@pytest.mark.asyncio
async def test_get_balance_zero():
    node = fresh_node()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        r = await client.get("/balance/CCdeadbeef" + "a" * 32)
    assert r.status_code == 200
    assert r.json()["balance"] == 0.0


@pytest.mark.asyncio
async def test_get_chain_has_genesis():
    node = fresh_node()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        r = await client.get("/chain")
    assert r.status_code == 200
    data = r.json()
    assert data["length"] == 1
    assert data["chain"][0]["header"]["index"] == 0


@pytest.mark.asyncio
async def test_mine_block():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    _, _, addr = generate_keypair()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        r = await client.post("/mine", json={"miner_address": addr})
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True
    assert data["height"] == 1


@pytest.mark.asyncio
async def test_mine_gives_reward():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    from src.core.chain import BLOCK_REWARD
    _, _, addr = generate_keypair()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        await client.post("/mine", json={"miner_address": addr})
        r = await client.get(f"/balance/{addr}")
    assert r.json()["balance"] == BLOCK_REWARD


@pytest.mark.asyncio
async def test_submit_transaction_no_funds():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    priv, _, _ = generate_keypair()
    _, _, recv = generate_keypair()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        r = await client.post("/transaction", json={
            "private_key": priv,
            "receiver": recv,
            "amount": 100.0,
        })
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_submit_transaction_with_funds():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    priv, _, addr = generate_keypair()
    _, _, recv = generate_keypair()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        # Mine a block to give addr some coins
        await client.post("/mine", json={"miner_address": addr})
        # Submit transaction
        r = await client.post("/transaction", json={
            "private_key": priv,
            "receiver": recv,
            "amount": 10.0,
        })
    assert r.status_code == 200
    assert r.json()["success"] is True


@pytest.mark.asyncio
async def test_mempool_contains_transaction():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    priv, _, addr = generate_keypair()
    _, _, recv = generate_keypair()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        await client.post("/mine", json={"miner_address": addr})
        await client.post("/transaction", json={
            "private_key": priv,
            "receiver": recv,
            "amount": 5.0,
        })
        r = await client.get("/mempool")
    assert r.json()["count"] == 1


@pytest.mark.asyncio
async def test_mempool_cleared_after_mine():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    priv, _, addr = generate_keypair()
    _, _, recv = generate_keypair()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        await client.post("/mine", json={"miner_address": addr})
        await client.post("/transaction", json={
            "private_key": priv,
            "receiver": recv,
            "amount": 5.0,
        })
        # Mine again — should include the tx
        await client.post("/mine", json={"miner_address": addr})
        r = await client.get("/mempool")
    assert r.json()["count"] == 0


@pytest.mark.asyncio
async def test_get_state():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    _, _, addr = generate_keypair()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        await client.post("/mine", json={"miner_address": addr})
        r = await client.get("/state")
    assert r.status_code == 200
    balances = r.json()["balances"]
    assert addr in balances


@pytest.mark.asyncio
async def test_get_peers_empty():
    node = fresh_node()
    async with AsyncClient(transport=ASGITransport(app=node.app), base_url="http://test") as client:
        r = await client.get("/peers")
    assert r.status_code == 200
    assert r.json()["peers"] == []


# ----------------------------------------------------------------
# P2P message handler tests
# ----------------------------------------------------------------

@pytest.mark.asyncio
async def test_handle_message_deduplication():
    """Same message_id must be processed only once."""
    node = fresh_node()
    from src.core.chain import BLOCK_REWARD
    from src.crypto.keys import generate_keypair
    from src.p2p.messages import create_message, MSG_HELLO

    _, _, addr = generate_keypair()
    msg = create_message(MSG_HELLO, {"url": "ws://peer:8001/ws"})

    await node.handle_message(msg)
    count_before = len(node.peers)
    # Send same message again
    await node.handle_message(msg)
    count_after = len(node.peers)
    assert count_before == count_after  # not added twice


@pytest.mark.asyncio
async def test_handle_new_transaction_message():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    from src.core.transaction import Transaction
    from src.p2p.messages import create_message, MSG_NEW_TRANSACTION

    priv, _, addr = generate_keypair()
    _, _, recv = generate_keypair()
    # Give addr funds
    b = node.blockchain.mine_block([], addr)
    node.blockchain.add_block(b)

    tx = Transaction.create(priv, recv, 5.0, nonce=0)
    msg = create_message(MSG_NEW_TRANSACTION, tx.to_dict())
    await node.handle_message(msg)

    assert tx.tx_id in node.mempool.transactions


@pytest.mark.asyncio
async def test_handle_new_block_message():
    node = fresh_node()
    from src.crypto.keys import generate_keypair
    from src.p2p.messages import create_message, MSG_NEW_BLOCK

    _, _, addr = generate_keypair()
    block = node.blockchain.mine_block([], addr)
    msg = create_message(MSG_NEW_BLOCK, block.to_dict())
    await node.handle_message(msg)

    assert node.blockchain.height == 1


@pytest.mark.asyncio
async def test_chain_propagation_scenario():
    """
    Simulated scenario: two nodes, node2 mines a block,
    node1 receives the NEW_BLOCK message and accepts it.
    """
    from src.core.chain import Blockchain
    from src.core.mempool import Mempool
    from src.crypto.keys import generate_keypair
    from src.p2p.messages import create_message, MSG_NEW_BLOCK
    import src.p2p.node as node_mod

    # Node 1 (fresh)
    node_mod.blockchain = Blockchain()
    node_mod.mempool = Mempool()
    node_mod.peers.clear()
    node_mod.seen_messages.clear()
    node_mod.my_ws_url = "ws://localhost:8000/ws"

    # Node 2 mines locally
    bc2 = Blockchain()
    _, _, miner = generate_keypair()
    block = bc2.mine_block([], miner)
    bc2.add_block(block)

    # Send the new block to node 1
    msg = create_message(MSG_NEW_BLOCK, block.to_dict())
    await node_mod.handle_message(msg)

    assert node_mod.blockchain.height == 1
    assert node_mod.blockchain.state.get_balance(miner) > 0
