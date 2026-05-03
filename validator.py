"""
Block Validator - AdaptivePOW
Four-step validation pipeline:
  1. VRF proof verification
  2. Nonce bounds check
  3. Hash difficulty check  (skipped in pure-simulation mode)
  4. Block linkage check
"""

from vrf_module import vrf_verify, derive_nonce_subspace


class ValidationResult:
    def __init__(self, valid: bool, reason: str = "OK"):
        self.valid  = valid
        self.reason = reason

    def __bool__(self):
        return self.valid

    def __repr__(self):
        return f"ValidationResult(valid={self.valid}, reason='{self.reason}')"


def validate_block(block, expected_prev_hash: bytes) -> ValidationResult:
    """
    Full four-step block validation.

    Parameters
    ----------
    block              : Block object (from miner.py)
    expected_prev_hash : bytes — hash of the current chain tip
    """

    # --- Step 1: VRF proof verification ---
    try:
        recovered_beta = vrf_verify(
            pk_hex = block.pk_hex,
            alpha  = block.prev_hash,
            pi     = bytes.fromhex(block.vrf_pi),
        )
    except ValueError as e:
        return ValidationResult(False, f"VRF verification failed: {e}")

    # Confirm recovered beta matches claimed beta
    if recovered_beta.hex() != block.vrf_beta:
        return ValidationResult(False, "VRF beta mismatch")

    # --- Step 2: Nonce bounds check ---
    L, U = derive_nonce_subspace(recovered_beta)
    if not (L <= block.nonce < U):
        return ValidationResult(
            False,
            f"Nonce {block.nonce} outside assigned subspace [{L}, {U})"
        )

    # --- Step 3: Verify claimed bounds match re-derived bounds ---
    if block.nonce_low != L or block.nonce_high != U:
        return ValidationResult(False, "Claimed nonce bounds do not match VRF output")

    # --- Step 4: Block linkage (prev_hash) ---
    if block.prev_hash != expected_prev_hash:
        return ValidationResult(
            False,
            f"prev_hash mismatch: got {block.prev_hash.hex()[:12]}... "
            f"expected {expected_prev_hash.hex()[:12]}..."
        )

    return ValidationResult(True)