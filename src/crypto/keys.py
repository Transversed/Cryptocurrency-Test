import hashlib
from ecdsa import SigningKey, VerifyingKey, SECP256k1


def generate_keypair() -> tuple[str, str, str]:
    """
    Generate a new ECDSA keypair and derive an address.
    Returns: (private_key_hex, public_key_hex, address)
    """
    sk = SigningKey.generate(curve=SECP256k1)
    vk = sk.get_verifying_key()
    private_key = sk.to_string().hex()
    public_key = vk.to_string().hex()
    address = derive_address(public_key)
    return private_key, public_key, address


def derive_address(public_key_hex: str) -> str:
    """
    Derive a wallet address from a public key.
    Uses SHA-256 then RIPEMD-160, prefixed with 'CC' (CryptoCoin).
    """
    pub_bytes = bytes.fromhex(public_key_hex)
    sha = hashlib.sha256(pub_bytes).digest()
    ripemd = hashlib.new("ripemd160", sha).digest()
    return "CC" + ripemd.hex()


def get_public_key_from_private(private_key_hex: str) -> str:
    """Derive public key from private key."""
    sk = SigningKey.from_string(bytes.fromhex(private_key_hex), curve=SECP256k1)
    vk = sk.get_verifying_key()
    return vk.to_string().hex()
