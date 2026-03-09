"""
P2P node: combines a FastAPI REST server, an inbound WebSocket server,
and outbound WebSocket connections to peers.

Architecture
------------
- REST endpoints allow wallet creation, transaction submission, mining,
  and chain inspection.
- The /ws WebSocket endpoint handles inbound P2P connections from other
  nodes.
- connect_to_peer() opens an outbound WebSocket connection to a peer and
  keeps it alive while the node is running.
- All messages carry a unique message_id; seen_messages prevents loops.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional, Set

import aiohttp
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.core.chain import Blockchain
from src.core.mempool import Mempool
from src.core.transaction import Transaction
from src.core.block import Block
from src.crypto.keys import generate_keypair, derive_address, get_public_key_from_private
from src.p2p.messages import (
    create_message,
    MSG_HELLO,
    MSG_NEW_TRANSACTION,
    MSG_NEW_BLOCK,
    MSG_GET_CHAIN,
    MSG_CHAIN,
    MSG_GET_PEERS,
    MSG_PEERS,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Node state (module-level singletons, one per process)
# ---------------------------------------------------------------------------

blockchain = Blockchain()
mempool = Mempool()

# Known peer WS URLs, e.g. {"ws://localhost:8001/ws"}
peers: Set[str] = set()

# message_id → True, prevents relaying the same message twice
seen_messages: Set[str] = set()

# Inbound WebSocket connections (peer_url -> FastAPI WebSocket)
inbound_connections: Dict[str, WebSocket] = {}

# Outbound WebSocket connections (peer_url -> aiohttp ClientWebSocketResponse)
outbound_connections: Dict[str, Any] = {}

# This node's own WS URL (set at startup)
my_ws_url: str = ""

# Mining lock – only one mining job at a time
_mining_lock = asyncio.Lock()


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(title="CryptoCoin Node")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Serve the frontend from the /frontend directory
import os

_frontend_path = os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
if os.path.isdir(_frontend_path):
    app.mount("/ui", StaticFiles(directory=_frontend_path, html=True), name="frontend")


# ---------------------------------------------------------------------------
# Pydantic request/response models
# ---------------------------------------------------------------------------

class NewTransactionRequest(BaseModel):
    private_key: str
    receiver: str
    amount: float


class ConnectPeerRequest(BaseModel):
    peer_url: str  # e.g. "ws://localhost:8001/ws"


class MineRequest(BaseModel):
    miner_address: str


# ---------------------------------------------------------------------------
# Broadcasting helpers
# ---------------------------------------------------------------------------

async def broadcast(message: dict, exclude_url: Optional[str] = None) -> None:
    """Send a message to all connected peers."""
    msg_str = json.dumps(message)

    # Outbound connections
    for url, ws in list(outbound_connections.items()):
        if url == exclude_url:
            continue
        try:
            await ws.send_str(msg_str)
        except Exception as exc:
            logger.warning("Broadcast failed to %s: %s", url, exc)
            outbound_connections.pop(url, None)

    # Inbound connections
    for url, ws in list(inbound_connections.items()):
        if url == exclude_url:
            continue
        try:
            await ws.send_text(msg_str)
        except Exception as exc:
            logger.warning("Broadcast failed to inbound %s: %s", url, exc)
            inbound_connections.pop(url, None)


async def send_to(url: str, message: dict) -> None:
    """Send a message to a specific peer."""
    msg_str = json.dumps(message)
    ws = outbound_connections.get(url) or inbound_connections.get(url)
    if ws:
        try:
            if hasattr(ws, "send_str"):
                await ws.send_str(msg_str)
            else:
                await ws.send_text(msg_str)
        except Exception as exc:
            logger.warning("Direct send to %s failed: %s", url, exc)


# ---------------------------------------------------------------------------
# Message handling (shared by inbound and outbound paths)
# ---------------------------------------------------------------------------

async def handle_message(
    msg: dict, source_url: Optional[str] = None, reply_ws=None
) -> None:
    """Process an incoming P2P message."""
    msg_id = msg.get("message_id")
    if not msg_id or msg_id in seen_messages:
        return
    seen_messages.add(msg_id)

    msg_type = msg.get("type")
    data = msg.get("data")

    if msg_type == MSG_HELLO:
        peer_url = data.get("url") if data else None
        if peer_url and peer_url != my_ws_url and peer_url not in peers:
            peers.add(peer_url)
            logger.info("Discovered new peer: %s", peer_url)
            asyncio.create_task(connect_to_peer(peer_url))

    elif msg_type == MSG_NEW_TRANSACTION:
        try:
            tx = Transaction.from_dict(data)
            if mempool.add_transaction(tx, blockchain.state):
                logger.info("New tx in mempool: %s", tx.tx_id[:12])
                await broadcast(msg, exclude_url=source_url)
        except Exception as exc:
            logger.warning("Invalid transaction received: %s", exc)

    elif msg_type == MSG_NEW_BLOCK:
        try:
            block = Block.from_dict(data)
            if blockchain.add_block(block):
                mempool.clear_included(block)
                logger.info(
                    "New block accepted #%d hash=%s",
                    block.header.index,
                    block.hash[:12],
                )
                await broadcast(msg, exclude_url=source_url)
            else:
                # Peer might be ahead – request their chain
                req = create_message(MSG_GET_CHAIN)
                if reply_ws:
                    if hasattr(reply_ws, "send_str"):
                        await reply_ws.send_str(json.dumps(req))
                    else:
                        await reply_ws.send_text(json.dumps(req))
        except Exception as exc:
            logger.warning("Invalid block received: %s", exc)

    elif msg_type == MSG_GET_CHAIN:
        chain_msg = create_message(MSG_CHAIN, blockchain.to_dict())
        if reply_ws:
            if hasattr(reply_ws, "send_str"):
                await reply_ws.send_str(json.dumps(chain_msg))
            else:
                await reply_ws.send_text(json.dumps(chain_msg))

    elif msg_type == MSG_CHAIN:
        try:
            raw_chain = data.get("chain", [])
            new_chain = [Block.from_dict(b) for b in raw_chain]
            replaced = blockchain.replace_chain(new_chain)
            if replaced:
                logger.info("Chain replaced, new height=%d", blockchain.height)
        except Exception as exc:
            logger.warning("Chain replacement failed: %s", exc)

    elif msg_type == MSG_GET_PEERS:
        peers_msg = create_message(MSG_PEERS, {"peers": list(peers)})
        if reply_ws:
            if hasattr(reply_ws, "send_str"):
                await reply_ws.send_str(json.dumps(peers_msg))
            else:
                await reply_ws.send_text(json.dumps(peers_msg))

    elif msg_type == MSG_PEERS:
        known = data.get("peers", []) if data else []
        for peer_url in known:
            if peer_url and peer_url != my_ws_url and peer_url not in peers:
                peers.add(peer_url)
                asyncio.create_task(connect_to_peer(peer_url))


# ---------------------------------------------------------------------------
# Inbound WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    peer_url: Optional[str] = None

    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)

            # Track the peer's URL once we get a HELLO
            if msg.get("type") == MSG_HELLO and msg.get("data"):
                peer_url = msg["data"].get("url")
                if peer_url:
                    inbound_connections[peer_url] = websocket

            await handle_message(msg, source_url=peer_url, reply_ws=websocket)

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("WebSocket error: %s", exc)
    finally:
        if peer_url:
            inbound_connections.pop(peer_url, None)


# ---------------------------------------------------------------------------
# Outbound peer connection
# ---------------------------------------------------------------------------

async def connect_to_peer(peer_url: str) -> None:
    """Open and maintain an outbound WebSocket connection to a peer."""
    if peer_url in outbound_connections or peer_url == my_ws_url:
        return

    try:
        async with aiohttp.ClientSession() as session:
            async with session.ws_connect(peer_url, heartbeat=30) as ws:
                outbound_connections[peer_url] = ws
                peers.add(peer_url)
                logger.info("Connected to peer %s", peer_url)

                # Announce ourselves
                hello = create_message(MSG_HELLO, {"url": my_ws_url})
                await ws.send_str(json.dumps(hello))

                # Request the peer's chain
                get_chain = create_message(MSG_GET_CHAIN)
                await ws.send_str(json.dumps(get_chain))

                # Request peer list
                get_peers = create_message(MSG_GET_PEERS)
                await ws.send_str(json.dumps(get_peers))

                async for ws_msg in ws:
                    if ws_msg.type == aiohttp.WSMsgType.TEXT:
                        data = json.loads(ws_msg.data)
                        await handle_message(data, source_url=peer_url, reply_ws=ws)
                    elif ws_msg.type in (
                        aiohttp.WSMsgType.CLOSED,
                        aiohttp.WSMsgType.ERROR,
                    ):
                        break

    except Exception as exc:
        logger.warning("Could not connect to %s: %s", peer_url, exc)
    finally:
        outbound_connections.pop(peer_url, None)


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    return {
        "node": my_ws_url,
        "height": blockchain.height,
        "peers": len(peers),
        "mempool": len(mempool.transactions),
    }


# -- Wallet --

@app.post("/wallet/new")
async def new_wallet():
    private_key, public_key, address = generate_keypair()
    return {
        "private_key": private_key,
        "public_key": public_key,
        "address": address,
    }


@app.get("/balance/{address}")
async def get_balance(address: str):
    return {
        "address": address,
        "balance": blockchain.state.get_balance(address),
        "nonce": blockchain.state.get_nonce(address),
    }


# -- Transactions --

@app.post("/transaction")
async def submit_transaction(req: NewTransactionRequest):
    try:
        public_key = get_public_key_from_private(req.private_key)
        sender = derive_address(public_key)
        nonce = blockchain.state.get_nonce(sender)
        tx = Transaction.create(req.private_key, req.receiver, req.amount, nonce)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Transaction creation failed: {exc}")

    if not mempool.add_transaction(tx, blockchain.state):
        raise HTTPException(status_code=400, detail="Transaction invalid or duplicate")

    msg = create_message(MSG_NEW_TRANSACTION, tx.to_dict())
    await broadcast(msg)
    return {"tx_id": tx.tx_id, "sender": sender, "success": True}


@app.get("/mempool")
async def get_mempool():
    return {"transactions": mempool.to_dict(), "count": len(mempool.transactions)}


# -- Mining --

@app.post("/mine")
async def mine_block(req: MineRequest):
    async with _mining_lock:
        txs = mempool.get_transactions()
        try:
            block = await asyncio.get_event_loop().run_in_executor(
                None, blockchain.mine_block, txs, req.miner_address
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Mining failed: {exc}")

        if not blockchain.add_block(block):
            raise HTTPException(status_code=500, detail="Mined block rejected by own chain")

        mempool.clear_included(block)
        msg = create_message(MSG_NEW_BLOCK, block.to_dict())
        await broadcast(msg)

        return {
            "block": block.to_dict(),
            "height": blockchain.height,
            "success": True,
        }


# -- Chain / State --

@app.get("/chain")
async def get_chain():
    return {
        "chain": [b.to_dict() for b in blockchain.chain],
        "length": len(blockchain.chain),
    }


@app.get("/chain/{index}")
async def get_block(index: int):
    if index < 0 or index >= len(blockchain.chain):
        raise HTTPException(status_code=404, detail="Block not found")
    return blockchain.chain[index].to_dict()


@app.get("/state")
async def get_state():
    return {"balances": blockchain.state.to_dict()}


# -- Peers --

@app.get("/peers")
async def get_peers():
    return {
        "peers": list(peers),
        "inbound": list(inbound_connections.keys()),
        "outbound": list(outbound_connections.keys()),
    }


@app.post("/peers/connect")
async def connect_peer(req: ConnectPeerRequest):
    peer_url = req.peer_url
    if peer_url == my_ws_url:
        raise HTTPException(status_code=400, detail="Cannot connect to self")
    peers.add(peer_url)
    asyncio.create_task(connect_to_peer(peer_url))
    return {"peer_url": peer_url, "success": True}
