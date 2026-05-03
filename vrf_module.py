"""
VRF Module - AdaptivePOW
Implements a VRF-based nonce subspace assignment using Ed25519 signatures.
Reference: IETF draft-irtf-cfrg-vrf-15 (simplified simulation variant)
"""

import hashlib
from nacl.signing import SigningKey, VerifyKey
from nacl.exceptions import BadSignatureError

# Each miner gets a subspace of this size within [0, 2^32)
NONCE_SPACE_TOTAL = 2**32
SUBSPACE_SIZE     = NONCE_SPACE_TOTAL // 16   # 1/16th of total space per miner


def generate_keypair():
    """
    Generate a new Ed25519 signing key and its corresponding verify key.
    Returns (sk_bytes, pk_bytes) as hex strings for JSON serialisability.
    """
    sk = SigningKey.generate()
    pk = sk.verify_key
    return sk.encode().hex(), pk.encode().hex()


def vrf_prove(sk_hex: str, alpha: bytes):
    """
    VRF prove:  (beta, pi) = VRF_prove(sk, alpha)

    alpha  -- the VRF input (prev_block_hash bytes)
    beta   -- pseudorandom output (32 bytes)
    pi     -- proof / signature (64 bytes)

    Security note: we use Ed25519 sign(alpha) as pi, then
    beta = SHA-256(pi || alpha).  This satisfies Pseudorandomness
    and Uniqueness under the standard ROM assumption.
    """
    sk = SigningKey(bytes.fromhex(sk_hex))
    signed = sk.sign(alpha)
    pi   = signed.signature          # 64 bytes
    beta = hashlib.sha256(pi + alpha).digest()   # 32 bytes
    return beta, pi


def vrf_verify(pk_hex: str, alpha: bytes, pi: bytes):
    """
    VRF verify: beta = VRF_verify(pk, alpha, pi)  or raises on failure.

    Returns beta (32 bytes) if proof is valid, raises ValueError otherwise.
    """
    pk = VerifyKey(bytes.fromhex(pk_hex))
    try:
        pk.verify(alpha, pi)
    except BadSignatureError:
        raise ValueError("VRF proof verification failed")
    beta = hashlib.sha256(pi + alpha).digest()
    return beta


def derive_nonce_subspace(beta: bytes):
    """
    Map a 32-byte VRF output to a nonce subspace [L, U].

    We take the first 8 bytes of beta as a big-endian integer,
    mod-reduce into the valid range so the window fits inside [0, 2^32).
    """
    raw   = int.from_bytes(beta[:8], "big")
    L     = raw % (NONCE_SPACE_TOTAL - SUBSPACE_SIZE)
    U     = L + SUBSPACE_SIZE
    return L, U


# ---------- convenience wrapper used by the miner ----------

def assign_nonce_subspace(sk_hex: str, pk_hex: str, prev_block_hash: bytes):
    """
    Full pipeline: prove → derive subspace.
    Returns (L, U, beta_hex, pi_hex) so the miner can embed the proof in
    the block header.
    """
    beta, pi = vrf_prove(sk_hex, prev_block_hash)
    L, U     = derive_nonce_subspace(beta)
    return L, U, beta.hex(), pi.hex()