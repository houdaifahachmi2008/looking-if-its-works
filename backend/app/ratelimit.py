"""Rate limiting for authentication endpoints.

- Keys on the real client IP: behind the Next.js proxy (and any load balancer) the TCP peer is the proxy,
  so the configured number of trusted proxy hops is read from X-Forwarded-For (AUD-02). Never trust more hops
  than you actually run, otherwise clients can spoof their IP.
- Additional per-account limits (e.g. failed logins per e-mail address) stop distributed password guessing.
- With REDIS_URL set, counters are shared by all API instances (fixed window, INCR + EXPIRE). Without it the
  limiter is per process, which is only adequate for a single instance."""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from .config import get_settings

ENABLED = True
_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()
_redis = None
_redis_url = None


def client_ip(request: Request) -> str:
    hops = get_settings().trusted_proxy_hops
    peer = request.client.host if request.client else "unknown"
    if hops <= 0:
        return peer
    chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    # The right-most `hops` entries were added by our own proxies; the entry before them is the client.
    # With hops=1 the last entry was appended by our proxy and is the client as that proxy saw it.
    if len(chain) >= hops:
        return chain[-hops]
    return peer


def _redis_client():
    global _redis, _redis_url
    url = get_settings().redis_url
    if not url:
        return None
    if _redis is None or _redis_url != url:
        import redis  # optional dependency, only needed when REDIS_URL is configured
        _redis, _redis_url = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5), url
    return _redis


def _hit(key: str, max_hits: int, window_s: int, count: bool = True) -> bool:
    """Registers a hit (if count) and returns True when the key is over its limit."""
    r = _redis_client()
    if r is not None:
        try:
            rk = f"rl:{key}:{int(time.time()) // window_s}"
            if not count:
                v = r.get(rk)
                return int(v or 0) >= max_hits
            n = r.incr(rk)
            if n == 1:
                r.expire(rk, window_s + 1)
            return n > max_hits
        except Exception:  # Redis unavailable: fall back to the local limiter rather than failing open entirely
            pass
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and q[0] < now - window_s:
            q.popleft()
        if len(q) >= max_hits:
            return True
        if count:
            q.append(now)
    return False


def limit(request: Request, bucket: str, max_hits: int, window_s: int) -> None:
    """Per-client-IP limit."""
    if ENABLED and _hit(f"{bucket}:ip:{client_ip(request)}", max_hits, window_s):
        raise HTTPException(429, "too_many_requests")


def check_key(bucket: str, key: str, max_hits: int, window_s: int) -> None:
    """Raise if a per-key limit (e.g. failed logins for one account) is already exhausted; does not count."""
    if ENABLED and _hit(f"{bucket}:key:{key}", max_hits, window_s, count=False):
        raise HTTPException(429, "too_many_requests")


def register_key(bucket: str, key: str, max_hits: int, window_s: int) -> None:
    if ENABLED:
        _hit(f"{bucket}:key:{key}", max_hits, window_s)


def is_blocked(bucket: str, key: str, max_hits: int, window_s: int) -> bool:
    return ENABLED and _hit(f"{bucket}:key:{key}", max_hits, window_s, count=False)


def clear_key(bucket: str, key: str, window_s: int) -> None:
    """Forget the hits of one key (e.g. a successful password reset lifts the login lockout)."""
    full = f"{bucket}:key:{key}"
    r = _redis_client()
    if r is not None:
        try:
            r.delete(f"rl:{full}:{int(time.time()) // window_s}")
        except Exception:
            pass
    with _lock:
        _hits.pop(full, None)


def reset() -> None:
    with _lock:
        _hits.clear()
