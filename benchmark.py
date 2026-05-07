"""
Phase 3 Benchmark Runner
Runs AdaptivePOW, Classical PoW, and Selfish Mining simulations
and produces a side-by-side comparison plot.
"""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from simulation_phase3 import run_adaptivepow_simulation
from classical_baseline import run_classical_simulation
from selfish_miner import run_selfish_simulation


def run_all():
    print("=" * 70)
    print("PHASE 3 BENCHMARK — Running all simulations")
    print("=" * 70)

    print("\n[1/3] AdaptivePOW")
    adaptivepow = run_adaptivepow_simulation()

    print("\n[2/3] Classical PoW Baseline")
    classical = run_classical_simulation()

    print("\n[3/3] AdaptivePOW + Selfish Mining Adversary")
    selfish = run_selfish_simulation()

    # ── Comparison Table ─────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print(f"{'Metric':<35} {'AdaptivePOW':>15} {'ClassicalPoW':>15}")
    print("=" * 70)
    metrics = [
        ("Collision Rate",       adaptivepow["collision_rate"],   classical["collision_rate"]),
        ("Gini Coefficient",     adaptivepow["gini_coefficient"], classical["gini_coefficient"]),
        ("Blocks Validated (%)", adaptivepow["blocks_validated"] / adaptivepow["total_blocks"] * 100, 100.0),
        ("VRF Prove (ms)",       adaptivepow["vrf_prove_ms"],     0.0),
        ("VRF Verify (ms)",      adaptivepow["vrf_verify_ms"],    0.0),
    ]
    for label, a, c in metrics:
        print(f"{label:<35} {a:>15.4f} {c:>15.4f}")

    print("\nSelfish Mining Detection:")
    print(f"  Adversary blocks:    {selfish['adversary_blocks']}")
    print(f"  Anomalies detected:  {selfish['adversary_anomalies']}")
    print(f"  Detection rate:      {selfish['detection_rate']*100:.1f}%")
    print(f"  False positives:     {selfish['honest_anomalies']}")

    # ── Save comparison JSON ─────────────────────────────────────────────────
    comparison = {
        "AdaptivePOW": adaptivepow,
        "ClassicalPoW": classical,
        "SelfishMining": selfish,
    }
    Path("comparison_results.json").write_text(json.dumps(comparison, indent=2))

    # ── Comparison Plot ──────────────────────────────────────────────────────
    fig, axes = plt.subplots(1, 3, figsize=(14, 5))

    # --- Collision Rate ---
    ax = axes[0]
    protocols = ["AdaptivePOW", "Classical PoW"]
    vals      = [adaptivepow["collision_rate"], classical["collision_rate"]]
    bars      = ax.bar(protocols, vals, color=["#2563EB", "#DC2626"], width=0.4)
    ax.bar_label(bars, fmt="%.3f", padding=3)
    ax.set_title("Nonce Collision Rate\n(lower is better)", fontsize=11)
    ax.set_ylabel("Collision Rate")
    ax.set_ylim(0, 1.2)

    # --- Gini Coefficient ---
    ax = axes[1]
    vals = [adaptivepow["gini_coefficient"], classical["gini_coefficient"]]
    bars = ax.bar(protocols, vals, color=["#2563EB", "#DC2626"], width=0.4)
    ax.bar_label(bars, fmt="%.4f", padding=3)
    ax.set_title("Gini Coefficient\n(lower = fairer rewards)", fontsize=11)
    ax.set_ylabel("Gini")
    ax.set_ylim(0, max(vals) * 1.4)

    # --- Selfish Mining Detection ---
    ax = axes[2]
    categories = ["Adversary\nBlocks", "Detected\nAnomalies", "False\nPositives"]
    vals       = [selfish["adversary_blocks"],
                  selfish["adversary_anomalies"],
                  selfish["honest_anomalies"]]
    bars = ax.bar(categories, vals,
                  color=["#6B7280", "#16A34A", "#F59E0B"], width=0.4)
    ax.bar_label(bars, padding=3)
    ax.set_title(f"Selfish Mining Detection\n(rate={selfish['detection_rate']*100:.1f}%)", fontsize=11)
    ax.set_ylabel("Count")

    fig.suptitle("AdaptivePOW Phase 3 — Benchmark Comparison (500 blocks)", fontsize=13, y=1.02)
    fig.tight_layout()
    fig.savefig("phase3_comparison.png", dpi=150, bbox_inches="tight")
    plt.close(fig)

    print("\n[OUT] Saved: comparison_results.json, phase3_comparison.png")
    return comparison


if __name__ == "__main__":
    run_all()