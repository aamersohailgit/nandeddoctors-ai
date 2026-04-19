"""Simple in-process token bucket. Per-provider instances live as module globals."""
import threading
import time


class TokenBucket:
    def __init__(self, rate_per_sec: float, capacity: int) -> None:
        self.rate = rate_per_sec
        self.capacity = capacity
        self._tokens = float(capacity)
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        delta = now - self._last
        self._tokens = min(self.capacity, self._tokens + delta * self.rate)
        self._last = now

    def try_acquire(self) -> bool:
        with self._lock:
            self._refill()
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return True
            return False

    def wait(self) -> None:
        while not self.try_acquire():
            time.sleep(1.0 / max(self.rate, 0.1))


# Per-provider singletons. Tune rates as limits are discovered in Day 2.
BUCKETS: dict[str, TokenBucket] = {
    "tavily": TokenBucket(rate_per_sec=2.0, capacity=5),
    "exa": TokenBucket(rate_per_sec=1.0, capacity=3),
    "firecrawl": TokenBucket(rate_per_sec=1.0, capacity=3),
    "apify": TokenBucket(rate_per_sec=0.5, capacity=2),
}
