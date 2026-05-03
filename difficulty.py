"""
Difficulty Adjustment Module - AdaptivePOW
Implements per-miner Exponential Moving Average (EMA) difficulty targeting.

Formula:  D_i(t) = alpha * D_i(t-1) + (1-alpha) * D_target(interval)
where D_target(interval) is derived from the observed block interval vs target.
"""

TARGET_BLOCK_INTERVAL = 10.0   # seconds (simulation target)
INITIAL_DIFFICULTY    = 0x00000000FFFF0000000000000000000000000000000000000000000000000000
MAX_DIFFICULTY        = 2**256 - 1


class DifficultyAdjuster:
    """
    Per-miner EMA difficulty tracker.

    Parameters
    ----------
    alpha : float
        Smoothing factor in (0, 1).
        Closer to 1  → slow adaptation (more stable).
        Closer to 0  → fast adaptation (more responsive).
    """

    def __init__(self, miner_id: str, alpha: float = 0.25):
        self.miner_id      = miner_id
        self.alpha         = alpha
        self.difficulty    = INITIAL_DIFFICULTY    # current target (lower = harder)
        self.last_block_time = None                # timestamp of last block
        self.block_intervals = []                  # history for anomaly detection

    def update(self, current_time: float):
        """
        Call this every time miner_id finds a valid block.
        Updates difficulty using EMA of observed block interval.

        Returns the new difficulty target.
        """
        if self.last_block_time is None:
            # First block — no interval yet, keep initial difficulty
            self.last_block_time = current_time
            return self.difficulty

        interval = current_time - self.last_block_time
        self.block_intervals.append(interval)
        self.last_block_time = current_time

        # D_target derived from ratio of observed vs desired interval
        # If miner is too fast → lower target (harder)
        # If miner is too slow → raise target (easier)
        ratio = interval / TARGET_BLOCK_INTERVAL
        ratio = max(0.25, min(ratio, 4.0))        # clamp to [0.25, 4] per Bitcoin spec

        new_target = int(self.difficulty * ratio)
        new_target = min(new_target, MAX_DIFFICULTY)
        new_target = max(new_target, 1)

        # EMA blend
        self.difficulty = int(
            self.alpha * self.difficulty + (1 - self.alpha) * new_target
        )
        return self.difficulty

    def is_anomalous(self, threshold_sigma: float = 3.0) -> bool:
        """
        Detect selfish-mining signature: block interval > threshold_sigma
        standard deviations from the miner's historical mean.
        Requires at least 5 data points to be meaningful.
        """
        if len(self.block_intervals) < 5:
            return False
        import statistics
        mean = statistics.mean(self.block_intervals)
        stdev = statistics.stdev(self.block_intervals)
        if stdev == 0:
            return False
        last = self.block_intervals[-1]
        return abs(last - mean) > threshold_sigma * stdev

    def get_stats(self) -> dict:
        import statistics
        intervals = self.block_intervals
        return {
            "miner_id":         self.miner_id,
            "current_difficulty": self.difficulty,
            "blocks_found":     len(intervals),
            "mean_interval":    round(statistics.mean(intervals), 3) if intervals else None,
            "stdev_interval":   round(statistics.stdev(intervals), 3) if len(intervals) > 1 else None,
        }