"""
Classical PoW Baseline Simulation - AdaptivePOW Phase 3
Identical setup to AdaptivePOW simulation but WITHOUT VRF partitioning.
All miners search the full nonce space [0, 2^32).
Used for direct comparison against AdaptivePOW results.
"""

import json
import csv
import random
import statistics
import hashlib
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ── Config (must match adaptivepow simulation for fair comparison) ──────────
CONFIG = {
    "seed":       42,
    "num_blocks": 500,
    "miners": [
        {"id": "MinerA", "hash_rate": 1000},
        {"id": "MinerB", "hash_rate": 500},
        {"id": "MinerC", "hash_rate": 200},
    ],
}

NONCE_SPACE   = 2**32
INITIAL_DIFF  = 0x00000000FFFF0000000000000000000000000000000000000000000000000000
TARGET_INTERVAL = 10.0
GENESIS_HASH  = bytes(32)


def gini(values):
    n = len(values)
    if n == 0 or sum(values) == 0:
        return 0.0
    s = sorted(values)
    cumsum = sum(v * (2 * (i + 1) - n - 1) for i, v in enumerate(s))
    return cumsum / (n * sum(s))


class ClassicalMiner:
    def __init__(self, miner_id, hash_rate):
        self.miner_id   = miner_id
        self.hash_rate  = hash_rate
        self.difficulty = INITIAL_DIFF
        self.last_time  = None
        self.blocks     = 0

    def mine(self, height, prev_hash, sim_time):
        rate        = self.hash_rate / self.difficulty
        mining_time = random.expovariate(max(rate, 1e-12))
        # Random nonce from FULL space — no partitioning
        nonce       = random.randint(0, NONCE_SPACE - 1)
        block_time  = sim_time + mining_time

        # Simple ratio difficulty update (classical Bitcoin style)
        if self.last_time is not None:
            interval = block_time - self.last_time
            ratio    = max(0.25, min(interval / TARGET_INTERVAL, 4.0))
            self.difficulty = int(self.difficulty * ratio)
            self.difficulty = max(1, min(self.difficulty, 2**256 - 1))

        self.last_time = block_time
        self.blocks   += 1
        return {
            "height":    height,
            "miner_id":  self.miner_id,
            "timestamp": round(block_time, 4),
            "nonce":     nonce,
            "nonce_low": 0,
            "nonce_high": NONCE_SPACE,
            "difficulty": self.difficulty,
        }, mining_time


def run_classical_simulation():
    random.seed(CONFIG["seed"])
    out_dir = Path(".")

    miners   = [ClassicalMiner(c["id"], c["hash_rate"]) for c in CONFIG["miners"]]
    log_rows = []
    sim_time = 0.0
    prev_hash = GENESIS_HASH

    print("Running Classical PoW baseline...")
    for height in range(1, CONFIG["num_blocks"] + 1):
        results    = [m.mine(height, prev_hash, sim_time) for m in miners]
        winner_idx = min(range(len(results)), key=lambda i: results[i][1])
        block, mining_time = results[winner_idx]
        sim_time  += mining_time

        # Simulate prev_hash
        prev_hash = hashlib.sha256(
            prev_hash + block["miner_id"].encode() + block["nonce"].to_bytes(4, "big")
        ).digest()

        log_rows.append(block)

    # ── Collision analysis ──────────────────────────────────────────────────
    # In classical PoW all miners search [0, 2^32) — full overlap every epoch
    # Collision rate = fraction of miner pairs that search overlapping spaces
    # Since all search [0, 2^32), every pair overlaps → rate = 1.0
    collision_rate = 1.0

    block_counts = {m.miner_id: m.blocks for m in miners}
    gini_coeff   = gini(list(block_counts.values()))

    all_intervals = []
    for m in miners:
        # Reconstruct intervals from log
        times = [r["timestamp"] for r in log_rows if r["miner_id"] == m.miner_id]
        for i in range(1, len(times)):
            all_intervals.append(times[i] - times[i-1])

    variance = round(statistics.variance(all_intervals), 4) if len(all_intervals) > 1 else 0

    summary = {
        "protocol":       "ClassicalPoW",
        "total_blocks":   CONFIG["num_blocks"],
        "block_counts":   block_counts,
        "gini_coefficient": round(gini_coeff, 4),
        "collision_rate": collision_rate,
        "block_interval_variance": variance,
    }

    # Save
    csv_path = out_dir / "classical_log.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=log_rows[0].keys())
        writer.writeheader()
        writer.writerows(log_rows)

    json_path = out_dir / "classical_summary.json"
    json_path.write_text(json.dumps(summary, indent=2))

    print(f"Classical PoW done. Gini={gini_coeff:.4f}, Collision={collision_rate:.3f}")
    return summary


if __name__ == "__main__":
    s = run_classical_simulation()
    print(json.dumps(s, indent=2))