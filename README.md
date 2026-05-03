# AdaptivePOW — Phase 2 Prototype

A difficulty-aware Proof-of-Work simulation using VRF-based nonce partitioning
and EMA per-miner difficulty adjustment.

## Setup

```bash
# Python 3.11+ required
pip install PyNaCl numpy matplotlib
```

## Run

```bash
cd adaptivepow/
python simulation.py
```

## Output

| File | Description |
|------|-------------|
| `simulation_log.csv` | Per-block log: miner, nonce, subspace, difficulty, timestamp |
| `summary.json` | Block counts, Gini coefficient, collision rate, variance |
| `block_distribution.png` | Bar chart of blocks found per miner |
| `difficulty_over_time.png` | EMA difficulty trace per miner over all blocks |

## Module Overview

| Module | Purpose |
|--------|---------|
| `vrf_module.py` | ECVRF-like prove/verify + nonce subspace derivation |
| `difficulty.py` | Per-miner EMA difficulty adjuster + anomaly detector |
| `miner.py` | Simulated miner node (Poisson mining model) |
| `validator.py` | Four-step block validator |
| `simulation.py` | Orchestration, analysis, CSV + plot output |

## Configuration

Edit the `CONFIG` dict at the top of `simulation.py`:

```python
CONFIG = {
    "seed":       42,       # random seed for reproducibility
    "num_blocks": 60,       # number of blocks to simulate
    "alpha":      0.25,     # EMA smoothing factor
    "miners": [
        {"id": "MinerA", "hash_rate": 1000},
        {"id": "MinerB", "hash_rate": 500},
        {"id": "MinerC", "hash_rate": 200},
    ],
}
```