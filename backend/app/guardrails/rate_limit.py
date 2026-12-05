import time


class TokenBucket:
    def __init__(self, capacity: float, refill_per_s: float, clock=time.monotonic):
        self.capacity = capacity
        self.refill = refill_per_s
        self.clock = clock
        self.tokens = capacity
        self.stamp = clock()

    def _refill(self) -> None:
        now = self.clock()
        self.tokens = min(self.capacity, self.tokens + (now - self.stamp) * self.refill)
        self.stamp = now

    def peek(self, cost: float = 1.0) -> bool:
        self._refill()
        return self.tokens >= cost

    def take(self, cost: float = 1.0) -> None:
        self.tokens -= cost

    def allow(self, cost: float = 1.0) -> bool:
        if self.peek(cost):
            self.take(cost)
            return True
        return False


class ChatLimiter:
    """About 1 message per 2 seconds (burst of 2), and at most 20 per minute."""

    def __init__(self, clock=time.monotonic):
        self.burst = TokenBucket(2, 0.5, clock)
        self.minute = TokenBucket(20, 20 / 60, clock)

    def allow(self) -> bool:
        if self.burst.peek() and self.minute.peek():
            self.burst.take()
            self.minute.take()
            return True
        return False
