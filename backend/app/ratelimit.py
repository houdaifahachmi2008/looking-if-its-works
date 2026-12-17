"""Small in-process sliding-window rate limiter for auth endpoints.
For multi-instance production deployments, put a shared limiter (e.g. at the proxy/WAF or Redis) in front."""
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[str, deque] = defaultdict(deque)
ENABLED = True


def limit(request: Request, bucket: str, max_hits: int, window_s: int) -> None:
    if not ENABLED:
        return
    key = f"{bucket}:{request.client.host if request.client else 'unknown'}"
    now = time.monotonic()
    q = _hits[key]
    while q and q[0] < now - window_s:
        q.popleft()
    if len(q) >= max_hits:
        raise HTTPException(429, "too_many_requests")
    q.append(now)
