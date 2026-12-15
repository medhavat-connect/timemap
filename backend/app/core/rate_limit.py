"""In-memory brute-force rate limiter for login attempts (5 failed attempts -> 15-min lock per IP+email)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Dict, List, Tuple


MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION_MINUTES = 15
ATTEMPT_WINDOW_MINUTES = 15


@dataclass
class _AttemptBucket:
    failures: List[datetime] = field(default_factory=list)
    locked_until: datetime | None = None


class LoginRateLimiter:
    """Tracks failed login attempts per (ip_address, email) pair and enforces 15-minute lockouts."""

    def __init__(
        self,
        *,
        max_attempts: int = MAX_FAILED_LOGIN_ATTEMPTS,
        window_minutes: int = ATTEMPT_WINDOW_MINUTES,
        lockout_minutes: int = LOCKOUT_DURATION_MINUTES,
    ) -> None:
        self.max_attempts = max_attempts
        self.window = timedelta(minutes=window_minutes)
        self.lockout_duration = timedelta(minutes=lockout_minutes)
        self._lock = Lock()
        self._buckets: Dict[Tuple[str, str], _AttemptBucket] = {}

    @staticmethod
    def _make_key(ip_address: str | None, email: str) -> Tuple[str, str]:
        return ((ip_address or "unknown").strip().lower(), email.strip().lower())

    def get_remaining_lockout_seconds(
        self,
        ip_address: str | None,
        email: str,
        *,
        now: datetime | None = None,
    ) -> int:
        """Return remaining lockout seconds (>0 if locked, 0 if allowed)."""
        current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        key = self._make_key(ip_address, email)
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None or bucket.locked_until is None:
                return 0
            if current >= bucket.locked_until:
                bucket.locked_until = None
                bucket.failures.clear()
                return 0
            remaining = int((bucket.locked_until - current).total_seconds())
            return max(1, remaining)

    def record_failure(
        self,
        ip_address: str | None,
        email: str,
        *,
        now: datetime | None = None,
    ) -> Tuple[bool, int]:
        """Record a failed attempt. Returns (just_locked_or_locked, retry_after_seconds)."""
        current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        key = self._make_key(ip_address, email)
        cutoff = current - self.window

        with self._lock:
            bucket = self._buckets.setdefault(key, _AttemptBucket())
            if bucket.locked_until is not None and current < bucket.locked_until:
                remaining = max(1, int((bucket.locked_until - current).total_seconds()))
                return True, remaining

            bucket.failures = [ts for ts in bucket.failures if ts > cutoff]
            bucket.failures.append(current)

            if len(bucket.failures) >= self.max_attempts:
                bucket.locked_until = current + self.lockout_duration
                return True, int(self.lockout_duration.total_seconds())

            return False, 0

    def record_success(self, ip_address: str | None, email: str) -> None:
        """Clear failure history upon successful login."""
        key = self._make_key(ip_address, email)
        with self._lock:
            self._buckets.pop(key, None)

    def clear(self) -> None:
        """Reset all rate-limit buckets (useful in test fixtures)."""
        with self._lock:
            self._buckets.clear()


login_rate_limiter = LoginRateLimiter()
