import time

from apps.leads.services.rate_limit import TokenBucket


def test_bucket_allows_burst_up_to_capacity():
    bucket = TokenBucket(rate_per_sec=1.0, capacity=3)
    assert bucket.try_acquire()
    assert bucket.try_acquire()
    assert bucket.try_acquire()
    assert not bucket.try_acquire()


def test_bucket_refills_over_time():
    bucket = TokenBucket(rate_per_sec=10.0, capacity=1)
    assert bucket.try_acquire()
    assert not bucket.try_acquire()
    time.sleep(0.2)
    assert bucket.try_acquire()


def test_wait_blocks_until_available():
    bucket = TokenBucket(rate_per_sec=20.0, capacity=1)
    bucket.try_acquire()
    t0 = time.monotonic()
    bucket.wait()
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.03  # ~50ms budget, allow jitter
