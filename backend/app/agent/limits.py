from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore, Lock
from time import monotonic
from uuid import UUID

from fastapi import HTTPException

MAX_CONCURRENT = 1
SHARED_MINUTE, SHARED_DAY = 4, 60
PERSONAL_MINUTE, PERSONAL_DAY = 2, 12
_inference = BoundedSemaphore(MAX_CONCURRENT)
_usage_lock = Lock()
_requests: deque[tuple[float, UUID | None]] = deque()


def usage_snapshot() -> dict[str, int]:
    with _usage_lock:
        now = monotonic()
        return {
            "last_minute": sum(timestamp > now - 60 for timestamp, _ in _requests),
            "last_day": sum(timestamp > now - 86400 for timestamp, _ in _requests),
            "shared_minute": SHARED_MINUTE, "shared_day": SHARED_DAY,
            "candidate_minute": PERSONAL_MINUTE, "candidate_day": PERSONAL_DAY,
            "max_concurrent": MAX_CONCURRENT,
        }


@contextmanager
def inference_slot() -> Iterator[None]:
    if not _inference.acquire(blocking=False):
        raise HTTPException(429, "The assistant is busy. Try Guided Mode or retry shortly.")
    try:
        yield
    finally:
        _inference.release()


@contextmanager
def admit_turn(account_id: UUID | None = None) -> Iterator[None]:
    with inference_slot():
        with _usage_lock:
            now = monotonic()
            while _requests and _requests[0][0] <= now - 86400:
                _requests.popleft()
            recent = [owner for timestamp, owner in _requests if timestamp > now - 60]
            personal_day = sum(owner == account_id for _, owner in _requests) if account_id is not None else 0
            if len(_requests) >= SHARED_DAY or len(recent) >= SHARED_MINUTE or (
                account_id is not None and (personal_day >= PERSONAL_DAY or recent.count(account_id) >= PERSONAL_MINUTE)
            ):
                raise HTTPException(429, "AI request limit reached. Guided Mode is available.")
            _requests.append((now, account_id))
        yield
