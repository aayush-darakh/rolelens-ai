from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore
from time import monotonic
from uuid import UUID

from fastapi import HTTPException

_inference = BoundedSemaphore(1)
_requests: deque[tuple[float, UUID | None]] = deque()


@contextmanager
def admit_turn(account_id: UUID | None = None) -> Iterator[None]:
    if not _inference.acquire(blocking=False):
        raise HTTPException(429, "The assistant is busy. Try Guided Mode or retry shortly.")
    try:
        now = monotonic()
        while _requests and _requests[0][0] <= now - 86400:
            _requests.popleft()
        recent = [owner for timestamp, owner in _requests if timestamp > now - 60]
        personal_day = sum(owner == account_id for _, owner in _requests) if account_id is not None else 0
        if len(_requests) >= 60 or len(recent) >= 4 or (
            account_id is not None and (personal_day >= 12 or recent.count(account_id) >= 2)
        ):
            raise HTTPException(429, "AI request limit reached. Guided Mode is available.")
        _requests.append((now, account_id))
        yield
    finally:
        _inference.release()
