"""
Entry point for a CryptoCoin node.

Usage
-----
# Start the first node (no peers)
python main.py --port 8000

# Start a second node and connect it to the first
python main.py --port 8001 --peers ws://localhost:8000/ws

# Start a third node connected to both
python main.py --port 8002 --peers ws://localhost:8000/ws ws://localhost:8001/ws
"""

import argparse
import asyncio
import logging

import uvicorn

from src.p2p import node as node_module

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


async def _startup(port: int, initial_peers: list[str]) -> None:
    """Connect to initial peers after the server has started."""
    node_module.my_ws_url = f"ws://localhost:{port}/ws"

    for peer_url in initial_peers:
        node_module.peers.add(peer_url)
        asyncio.create_task(node_module.connect_to_peer(peer_url))


def main() -> None:
    parser = argparse.ArgumentParser(description="CryptoCoin node")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on")
    parser.add_argument(
        "--peers",
        nargs="*",
        default=[],
        metavar="WS_URL",
        help="Initial peer WebSocket URLs (e.g. ws://localhost:8001/ws)",
    )
    parser.add_argument(
        "--log-level",
        default="info",
        choices=["debug", "info", "warning", "error"],
        help="Log level",
    )
    args = parser.parse_args()

    # Register startup hook
    node_module.app.add_event_handler(
        "startup",
        lambda: asyncio.ensure_future(_startup(args.port, args.peers)),
    )

    print(f"\n{'='*60}")
    print(f"  CryptoCoin Node")
    print(f"  REST API : http://localhost:{args.port}")
    print(f"  P2P WS   : ws://localhost:{args.port}/ws")
    print(f"  Frontend : http://localhost:{args.port}/ui")
    if args.peers:
        print(f"  Peers    : {', '.join(args.peers)}")
    print(f"{'='*60}\n")

    uvicorn.run(
        node_module.app,
        host="0.0.0.0",
        port=args.port,
        log_level=args.log_level,
    )


if __name__ == "__main__":
    main()
