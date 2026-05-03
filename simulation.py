"""
Simulation Harness - AdaptivePOW
Runs 3 heterogeneous miners for N blocks and outputs:
  - Console log of each block event
  - CSV log  →  simulation_log.csv
  - Plots    →  block_distribution.png, difficulty_over_time.png
  - Summary  →  summary.json
"""

import json
import csv
import random
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")          # headless — no display needed
import matplotlib.pyplot as plt

from vrf_module  import generate_keypair
from miner       import Miner
from validator   import validate_block

# ── Configuration ──────────────────────────────────────────────────────────────
CONFIG = {
    "seed":         42,
    "num_blocks":   60,        # blocks to simulate
    "alpha":        0.25,      # EMA smoothing factor
    "miners": [
        {"id": "MinerA", "hash_rate": 1000},   # high hash rate
        {"id": "MinerB", "hash_rate": 500},    # medium
        {"id": "MinerC", "hash_rate": 200},    # low
    ],
}

GENESIS_HASH = bytes(32)       # 32 zero bytes


# ── Gini coefficient ────────────────────────────────────────────────────────────
def gini(values):
    """Compute Gini coefficient (0 = perfect equality, 1 = total inequality)."""
    n = len(values)
    if n == 0 or sum(values) == 0:
        return 0.0
    s = sorted(values)
    cumsum = 0
    for i, v in enumerate(s):
        cumsum += v * (2 * (i + 1) - n - 1)
    return cumsum / (n * sum(s))


# ── Nonce overlap detector ──────────────────────────────────────────────────────
def count_subspace_overlaps(log_rows):
    """
    Count block pairs where the two miners' nonce subspaces overlap.
    Returns (overlap_count, total_pairs).
    """
    overlaps = 0
    n = len(log_rows)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = log_rows[i], log_rows[j]
            if a["prev_hash"] != b["prev_hash"]:
                continue          # different epochs — skip
            # overlap if intervals intersect
            if not (a["nonce_high"] <= b["nonce_low"] or
                    b["nonce_high"] <= a["nonce_low"]):
                overlaps += 1
    total_pairs = sum(1 for i in range(n) for j in range(i+1, n)
                      if log_rows[i]["prev_hash"] == log_rows[j]["prev_hash"])
    return overlaps, max(total_pairs, 1)


# ── Main simulation ─────────────────────────────────────────────────────────────
def run_simulation():
    random.seed(CONFIG["seed"])
    out_dir = Path(".")

    # Generate keys for each miner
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
        print(f"[INIT] {cfg['id']}  pk={pk_hex[:16]}...  "
              f"hash_rate={cfg['hash_rate']} H/s")

    # Chain state
    chain          = []
    prev_hash      = GENESIS_HASH
    sim_time       = 0.0
    log_rows       = []
    difficulty_log = {m.miner_id: [] for m in miners}

    print(f"\n{'─'*70}")
    print(f"{'Blk':>4}  {'Winner':<8}  {'Time':>8}  {'Nonce':>12}  "
          f"{'SubL':>12}  {'SubH':>12}  {'Difficulty':>18}  Valid")
    print(f"{'─'*70}")

    for height in range(1, CONFIG["num_blocks"] + 1):

        # Each miner races — pick the one with smallest mining_time
        results = [m.mine(height, prev_hash, sim_time) for m in miners]
        winner_idx = min(range(len(results)), key=lambda i: results[i][1])
        winner_block, mining_time = results[winner_idx]
        winner = miners[winner_idx]

        sim_time += mining_time

        # Validate the winning block
        result = validate_block(winner_block, prev_hash)

        print(f"{height:>4}  {winner.miner_id:<8}  "
              f"{sim_time:>8.2f}s  "
              f"{winner_block.nonce:>12}  "
              f"{winner_block.nonce_low:>12}  "
              f"{winner_block.nonce_high:>12}  "
              f"{winner_block.difficulty:>18}  "
              f"{'✓' if result.valid else '✗ ' + result.reason}")

        chain.append(winner_block)
        prev_hash = winner_block.block_hash

        # Logging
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

    # ── Analysis ────────────────────────────────────────────────────────────────
    block_counts = {m.miner_id: 0 for m in miners}
    for row in log_rows:
        block_counts[row["miner_id"]] += 1

    overlaps, total_pairs = count_subspace_overlaps(log_rows)
    collision_rate = overlaps / total_pairs if total_pairs else 0.0

    gini_coeff = gini(list(block_counts.values()))

    intervals_per_miner = {m.miner_id: m.adjuster.block_intervals for m in miners}
    variance_per_miner  = {
        mid: round(statistics.variance(iv), 4) if len(iv) > 1 else 0.0
        for mid, iv in intervals_per_miner.items()
    }

    summary = {
        "total_blocks":       CONFIG["num_blocks"],
        "simulation_duration_s": round(sim_time, 2),
        "block_counts":       block_counts,
        "gini_coefficient":   round(gini_coeff, 4),
        "collision_rate":     round(collision_rate, 4),
        "variance_per_miner": variance_per_miner,
    }

    print(f"\n{'─'*70}")
    print("SUMMARY")
    print(json.dumps(summary, indent=2))

    # ── Save outputs ────────────────────────────────────────────────────────────

    # CSV
    csv_path = out_dir / "simulation_log.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=log_rows[0].keys())
        writer.writeheader()
        writer.writerows(log_rows)
    print(f"\n[OUT] CSV  → {csv_path}")

    # JSON summary
    json_path = out_dir / "summary.json"
    json_path.write_text(json.dumps(summary, indent=2))
    print(f"[OUT] JSON → {json_path}")

    # ── Plots ───────────────────────────────────────────────────────────────────

    # Plot 1: Block distribution (bar chart)
    fig, ax = plt.subplots(figsize=(7, 4))
    ids     = list(block_counts.keys())
    counts  = list(block_counts.values())
    colors  = ["#2563EB", "#16A34A", "#DC2626"]
    bars    = ax.bar(ids, counts, color=colors, width=0.5)
    ax.bar_label(bars, padding=3)
    ax.set_title("AdaptivePOW — Block Discovery Distribution", fontsize=13, pad=10)
    ax.set_ylabel("Blocks Found")
    ax.set_xlabel("Miner")
    ax.set_ylim(0, max(counts) * 1.25)
    ax.text(0.98, 0.95, f"Gini = {gini_coeff:.3f}",
            transform=ax.transAxes, ha="right", va="top",
            fontsize=10, bbox=dict(boxstyle="round", fc="white", ec="grey"))
    fig.tight_layout()
    p1 = out_dir / "block_distribution.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    print(f"[OUT] Plot → {p1}")

    # Plot 2: Per-miner difficulty over time
    fig, ax = plt.subplots(figsize=(9, 4))
    line_styles = ["-", "--", ":"]
    for (mid, diff_series), ls, color in zip(difficulty_log.items(),
                                              line_styles, colors):
        ax.plot(range(1, len(diff_series) + 1), diff_series,
                label=mid, linestyle=ls, color=color, linewidth=1.8)
    ax.set_title("AdaptivePOW — Per-Miner EMA Difficulty Over Time", fontsize=13, pad=10)
    ax.set_xlabel("Block Height")
    ax.set_ylabel("Difficulty Target")
    ax.legend()
    fig.tight_layout()
    p2 = out_dir / "difficulty_over_time.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    print(f"[OUT] Plot → {p2}")

    return summary


if __name__ == "__main__":
    run_simulation()