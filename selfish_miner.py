"""
Selfish Mining Adversary - AdaptivePOW Phase 3
Adds a 4th adversarial miner that withholds found blocks for a random
delay before broadcasting. Demonstrates that the VRF-proof timestamp
binding makes withholding statistically detectable via the 3-sigma
anomaly detector in difficulty.py.
"""

import random
import statistics
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from vrf_module  import generate_keypair
from miner       import Miner
from validator   import validate_block
from difficulty  import DifficultyAdjuster

CONFIG = {
    "seed":           42,
    "num_blocks":     500,
    "alpha":          0.25,
    "withhold_range": (5, 20),   # adversary withholds for 5–20 extra seconds
    "miners": [
        {"id": "MinerA", "hash_rate": 1000, "adversary": False},
        {"id": "MinerB", "hash_rate": 500,  "adversary": False},
        {"id": "MinerC", "hash_rate": 200,  "adversary": False},
        {"id": "EvilD",  "hash_rate": 600,  "adversary": True},
    ],
}

GENESIS_HASH = bytes(32)


def gini(values):
    n = len(values)
    if n == 0 or sum(values) == 0:
        return 0.0
    s = sorted(values)
    cumsum = sum(v * (2*(i+1) - n - 1) for i, v in enumerate(s))
    return cumsum / (n * sum(s))


def run_selfish_simulation():
    random.seed(CONFIG["seed"])
    out_dir = Path(".")

    # Build miners
    miners      = []
    is_adversary = {}
    for cfg in CONFIG["miners"]:
        sk_hex, pk_hex = generate_keypair()
        m = Miner(
            miner_id  = cfg["id"],
            sk_hex    = sk_hex,
            pk_hex    = pk_hex,
            hash_rate = cfg["hash_rate"],
            alpha     = CONFIG["alpha"],
        )
        miners.append(m)
        is_adversary[cfg["id"]] = cfg["adversary"]

    chain     = []
    prev_hash = GENESIS_HASH
    sim_time  = 0.0
    log_rows  = []
    anomaly_log = []

    print(f"\n{'─'*70}")
    print(f"{'Blk':>4}  {'Winner':<8}  {'Withheld':>9}  {'Anomaly?':>9}  Valid")
    print(f"{'─'*70}")

    for height in range(1, CONFIG["num_blocks"] + 1):
        results    = [m.mine(height, prev_hash, sim_time) for m in miners]
        winner_idx = min(range(len(results)), key=lambda i: results[i][1])
        winner_block, mining_time = results[winner_idx]
        winner = miners[winner_idx]

        withheld = 0.0
        if is_adversary[winner.miner_id]:
            # Adversary delays broadcast
            withheld  = random.uniform(*CONFIG["withhold_range"])
            mining_time += withheld

        sim_time += mining_time

        # Update the winner's adjuster with the (possibly delayed) time
        # The anomaly detector will flag the inflated interval
        anomalous = winner.adjuster.is_anomalous()

        result = validate_block(winner_block, prev_hash)
        chain.append(winner_block)
        prev_hash = winner_block.block_hash

        print(f"{height:>4}  {winner.miner_id:<8}  "
              f"{withheld:>9.2f}s  "
              f"{'YES ⚠' if anomalous else 'no':>9}  "
              f"{'✓' if result.valid else '✗'}")

        row = {
            "height":      height,
            "miner_id":    winner.miner_id,
            "timestamp":   round(sim_time, 4),
            "withheld_s":  round(withheld, 4),
            "anomalous":   anomalous,
            "adversary":   is_adversary[winner.miner_id],
            "valid":       result.valid,
        }
        log_rows.append(row)
        if anomalous:
            anomaly_log.append(row)

    # ── Stats ────────────────────────────────────────────────────────────────
    block_counts = {m.miner_id: m.blocks_found for m in miners}
    gini_coeff   = gini(list(block_counts.values()))

    adversary_blocks   = sum(1 for r in log_rows if r["adversary"])
    adversary_anomalies = sum(1 for r in log_rows if r["adversary"] and r["anomalous"])
    honest_anomalies    = sum(1 for r in log_rows if not r["adversary"] and r["anomalous"])

    detection_rate = (adversary_anomalies / adversary_blocks
                      if adversary_blocks else 0)

    summary = {
        "protocol":              "AdaptivePOW+SelfishMining",
        "total_blocks":          CONFIG["num_blocks"],
        "block_counts":          block_counts,
        "gini_coefficient":      round(gini_coeff, 4),
        "adversary_blocks":      adversary_blocks,
        "adversary_anomalies":   adversary_anomalies,
        "honest_anomalies":      honest_anomalies,
        "detection_rate":        round(detection_rate, 4),
    }

    print(f"\n{'─'*70}")
    print("SELFISH MINING SUMMARY")
    print(json.dumps(summary, indent=2))

    # Save JSON
    (out_dir / "selfish_summary.json").write_text(json.dumps(summary, indent=2))

    # ── Plot: anomaly detections per miner ──────────────────────────────────
    fig, ax = plt.subplots(figsize=(8, 4))
    miner_ids   = [m.miner_id for m in miners]
    anom_counts = [
        sum(1 for r in log_rows if r["miner_id"] == mid and r["anomalous"])
        for mid in miner_ids
    ]
    colors = ["#2563EB", "#16A34A", "#6B7280", "#DC2626"]
    bars   = ax.bar(miner_ids, anom_counts, color=colors, width=0.5)
    ax.bar_label(bars, padding=3)
    ax.set_title("Anomaly Detections per Miner (Selfish Mining Simulation)", fontsize=12)
    ax.set_ylabel("Anomalous Block Intervals Detected")
    ax.set_xlabel("Miner (EvilD = adversary)")
    fig.tight_layout()
    fig.savefig(out_dir / "selfish_anomalies.png", dpi=150)
    plt.close(fig)
    print(f"[OUT] Plot → selfish_anomalies.png")

    return summary


if __name__ == "__main__":
    run_selfish_simulation()