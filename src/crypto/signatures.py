from ecdsa import SigningKey, VerifyingKey, SECP256k1, BadSignatureError


def sign(private_key_hex: str, message: str) -> str:
    """
    Sign a message with a private key.
    Returns the signature as a hex string.
    """
    sk = SigningKey.from_string(bytes.fromhex(private_key_hex), curve=SECP256k1)
    signature = sk.sign(message.encode("utf-8"))
    return signature.hex()


def verify(public_key_hex: str, message: str, signature_hex: str) -> bool:
    """
    Verify a signature against a public key and message.
    Returns True if valid, False otherwise.
    """
    try:
        vk = VerifyingKey.from_string(bytes.fromhex(public_key_hex), curve=SECP256k1)
        return vk.verify(bytes.fromhex(signature_hex), message.encode("utf-8"))
    except BadSignatureError:
        return False
    except Exception:
        return False
