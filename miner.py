"""
Miner Module - AdaptivePOW
Simulates a miner node that:
  1. Calls the VRF to get its assigned nonce subspace
  2. "Mines" within that subspace (Poisson-modelled, no actual hashing at scale)
  3. Produces a block dict containing the VRF proof for validation
"""

import hashlib
import random
import time as _time

from vrf_module import assign_nonce_subspace
from difficulty import DifficultyAdjuster, TARGET_BLOCK_INTERVAL


def _double_sha256(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


class Block:
    """Lightweight block representation."""

    def __init__(self, height, prev_hash, miner_id, pk_hex,
                 nonce, nonce_low, nonce_high,
                 vrf_beta_hex, vrf_pi_hex,
                 difficulty, timestamp):
        self.height      = height
        self.prev_hash   = prev_hash          # bytes
        self.miner_id    = miner_id
        self.pk_hex      = pk_hex
        self.nonce       = nonce
        self.nonce_low   = nonce_low
        self.nonce_high  = nonce_high
        self.vrf_beta    = vrf_beta_hex
        self.vrf_pi      = vrf_pi_hex
        self.difficulty  = difficulty
        self.timestamp   = timestamp
        self.block_hash  = self._compute_hash()

    def _compute_hash(self) -> bytes:
        header = (
            self.prev_hash
            + self.miner_id.encode()
            + self.nonce.to_bytes(4, "big")
            + bytes.fromhex(self.vrf_pi)
        )
        return _double_sha256(header)

    def to_dict(self) -> dict:
        return {
            "height":     self.height,
            "prev_hash":  self.prev_hash.hex(),
            "miner_id":   self.miner_id,
            "pk_hex":     self.pk_hex,
            "nonce":      self.nonce,
            "nonce_low":  self.nonce_low,
            "nonce_high": self.nonce_high,
            "vrf_beta":   self.vrf_beta,
            "vrf_pi":     self.vrf_pi,
            "difficulty": self.difficulty,
            "timestamp":  round(self.timestamp, 4),
            "block_hash": self.block_hash.hex(),
        }


class Miner:
    """
    Simulated miner node.

    hash_rate : int
        Hashes per second (used to model mining time via Poisson process).
    """

    def __init__(self, miner_id: str, sk_hex: str, pk_hex: str,
                 hash_rate: int, alpha: float = 0.25):
        self.miner_id   = miner_id
        self.sk_hex     = sk_hex
        self.pk_hex     = pk_hex
        self.hash_rate  = hash_rate
        self.adjuster   = DifficultyAdjuster(miner_id, alpha)
        self.blocks_found = 0

    def mine(self, height: int, prev_hash: bytes, sim_time: float) -> Block:
        """
        Attempt to mine one block given the current chain tip.

        Returns a Block object (always succeeds — the simulation
        samples the *time* it would take via an exponential draw).
        """
        # --- Step 1: VRF subspace assignment ---
        L, U, beta_hex, pi_hex = assign_nonce_subspace(
            self.sk_hex, self.pk_hex, prev_hash
        )

        # --- Step 2: Simulated mining time ---
        # Expected hashes to find a block ≈ difficulty / hash_rate
        # Model as Exponential(rate = hash_rate / difficulty)
        difficulty = self.adjuster.difficulty
        rate = self.hash_rate / difficulty          # blocks per second (expected)
        mining_time = random.expovariate(max(rate, 1e-12))

        # --- Step 3: Pick a "winning" nonce inside the subspace ---
        nonce = random.randint(L, U - 1)

        # --- Step 4: Difficulty update ---
        block_time = sim_time + mining_time
        self.adjuster.update(block_time)
        self.blocks_found += 1

        block = Block(
            height     = height,
            prev_hash  = prev_hash,
            miner_id   = self.miner_id,
            pk_hex     = self.pk_hex,
            nonce      = nonce,
            nonce_low  = L,
            nonce_high = U,
            vrf_beta_hex = beta_hex,
            vrf_pi_hex   = pi_hex,
            difficulty   = difficulty,
            timestamp    = block_time,
        )
        return block, mining_time