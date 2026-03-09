import uuid
from typing import Any

# Message type constants
MSG_HELLO = "hello"
MSG_NEW_TRANSACTION = "new_transaction"
MSG_NEW_BLOCK = "new_block"
MSG_GET_CHAIN = "get_chain"
MSG_CHAIN = "chain"
MSG_GET_PEERS = "get_peers"
MSG_PEERS = "peers"


def create_message(msg_type: str, data: Any = None) -> dict:
    """
    Create a P2P message with a unique message_id for deduplication.
    Every node that relays a message checks the message_id; if already
    seen it is silently discarded (anti-loop mechanism).
    """
    return {
        "type": msg_type,
        "data": data,
        "message_id": str(uuid.uuid4()),
    }
