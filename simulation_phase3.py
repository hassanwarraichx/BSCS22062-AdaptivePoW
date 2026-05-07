"""
AdaptivePOW Simulation - Phase 3 (500 blocks)
Extended from Phase 2 with:
- 500 blocks for statistical validity
- VRF timing benchmark (prove + verify overhead)
- Full metric output for comparison against classical baseline
"""

import json
import csv
import random
import time as _time
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from vrf_module  import generate_keypair, vrf_prove, vrf_verify
from miner       import Miner
from validator   import validate_block

CONFIG = {
    "seed":       42,
    "num_blocks": 500,
    "alpha":      0.25,
    "miners": [
        {"id": "MinerA", "hash_rate": 1000},
        {"id": "MinerB", "hash_rate": 500},
        {"id": "MinerC", "hash_rate": 200},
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


def benchmark_vrf(sk_hex, pk_hex, n_trials=1000):
    """
    Measure average VRF prove and verify time in milliseconds.
    """
    alpha = bytes(32)

    # Prove
    t0 = _time.perf_counter()
    for _ in range(n_trials):
        beta, pi = vrf_prove(sk_hex, alpha)
    prove_ms = (_time.perf_counter() - t0) / n_trials * 1000

    # Verify
    t0 = _time.perf_counter()
    for _ in range(n_trials):
        vrf_verify(pk_hex, alpha, pi)
    verify_ms = (_time.perf_counter() - t0) / n_trials * 1000

    return round(prove_ms, 4), round(verify_ms, 4)


def count_subspace_overlaps(log_rows):
    overlaps     = 0
    total_pairs  = 0
    # Group by prev_hash (epoch)
    epochs = {}
    for r in log_rows:
        epochs.setdefault(r["prev_hash"], []).append(r)

    for epoch_rows in epochs.values():
        n = len(epoch_rows)
        for i in range(n):
            for j in range(i+1, n):
                total_pairs += 1
                a, b = epoch_rows[i], epoch_rows[j]
                if not (a["nonce_high"] <= b["nonce_low"] or
                        b["nonce_high"] <= a["nonce_low"]):
                    overlaps += 1

    return overlaps, max(total_pairs, 1)


def run_adaptivepow_simulation():
    random.seed(CONFIG["seed"])
    out_dir = Path(".")

    # Generate keys and build miners
    miners = []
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

    # VRF benchmark
    sk_hex, pk_hex = generate_keypair()
    prove_ms, verify_ms = benchmark_vrf(sk_hex, pk_hex)
    print(f"[BENCH] VRF prove: {prove_ms} ms/op | VRF verify: {verify_ms} ms/op")

    chain          = []
    prev_hash      = GENESIS_HASH
    sim_time       = 0.0
    log_rows       = []
    difficulty_log = {m.miner_id: [] for m in miners}
    valid_count    = 0

    print(f"\nRunning AdaptivePOW simulation ({CONFIG['num_blocks']} blocks)...")

    for height in range(1, CONFIG["num_blocks"] + 1):
        results    = [m.mine(height, prev_hash, sim_time) for m in miners]
        winner_idx = min(range(len(results)), key=lambda i: results[i][1])
        winner_block, mining_time = results[winner_idx]
        winner = miners[winner_idx]
        sim_time += mining_time

        result = validate_block(winner_block, prev_hash)
        if result.valid:
            valid_count += 1

        chain.append(winner_block)
        prev_hash = winner_block.block_hash

        row = {
            "height":     height,
            "miner_id":   winner.miner_id,
            "timestamp":  round(sim_time, 4),
            "nonce":      winner_block.nonce,
            "nonce_low":  winner_block.nonce_low,
            "nonce_high": winner_block.nonce_high,
            "difficulty": winner_block.difficulty,
            "prev_hash":  winner_block.prev_hash.hex(),
            "valid":      result.valid,
        }
        log_rows.append(row)

        for m in miners:
            difficulty_log[m.miner_id].append(m.adjuster.difficulty)

    # ── Metrics ─────────────────────────────────────────────────────────────
    block_counts = {m.miner_id: m.blocks_found for m in miners}
    gini_coeff   = gini(list(block_counts.values()))

    overlaps, total_pairs = count_subspace_overlaps(log_rows)
    collision_rate = overlaps / total_pairs

    all_intervals = []
    for m in miners:
        all_intervals.extend(m.adjuster.block_intervals)
    variance = round(statistics.variance(all_intervals), 4) if len(all_intervals) > 1 else 0

    summary = {
        "protocol":                 "AdaptivePOW",
        "total_blocks":             CONFIG["num_blocks"],
        "blocks_validated":         valid_count,
        "block_counts":             block_counts,
        "gini_coefficient":         round(gini_coeff, 4),
        "collision_rate":           round(collision_rate, 6),
        "block_interval_variance":  variance,
        "vrf_prove_ms":             prove_ms,
        "vrf_verify_ms":            verify_ms,
    }

    print(f"\nAdaptivePOW done.")
    print(json.dumps(summary, indent=2))

    # Save CSV
    csv_path = out_dir / "adaptivepow_log.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=log_rows[0].keys())
        writer.writeheader()
        writer.writerows(log_rows)

    # Save JSON
    (out_dir / "adaptivepow_summary.json").write_text(json.dumps(summary, indent=2))

    # ── Plots ────────────────────────────────────────────────────────────────
    colors = ["#2563EB", "#16A34A", "#DC2626"]

    # Plot 1: Block distribution
    fig, ax = plt.subplots(figsize=(7, 4))
    ids    = list(block_counts.keys())
    counts = list(block_counts.values())
    bars   = ax.bar(ids, counts, color=colors, width=0.5)
    ax.bar_label(bars, padding=3)
    ax.set_title(f"AdaptivePOW — Block Distribution ({CONFIG['num_blocks']} blocks)", fontsize=12)
    ax.set_ylabel("Blocks Found")
    ax.set_xlabel("Miner")
    ax.text(0.98, 0.95, f"Gini = {gini_coeff:.4f}",
            transform=ax.transAxes, ha="right", va="top", fontsize=10,
            bbox=dict(boxstyle="round", fc="white", ec="grey"))
    fig.tight_layout()
    fig.savefig(out_dir / "adaptivepow_block_dist.png", dpi=150)
    plt.close(fig)

    # Plot 2: Difficulty over time
    fig, ax = plt.subplots(figsize=(10, 4))
    for (mid, series), ls, color in zip(difficulty_log.items(),
                                         ["-","--",":"], colors):
        ax.plot(range(1, len(series)+1), series, label=mid,
                linestyle=ls, color=color, linewidth=1.5)
    ax.set_title("AdaptivePOW — Per-Miner EMA Difficulty", fontsize=12)
    ax.set_xlabel("Block Height")
    ax.set_ylabel("Difficulty Target")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "adaptivepow_difficulty.png", dpi=150)
    plt.close(fig)

    print(f"[OUT] Saved: adaptivepow_log.csv, adaptivepow_summary.json, plots")
    return summary


if __name__ == "__main__":
    run_adaptivepow_simulation()