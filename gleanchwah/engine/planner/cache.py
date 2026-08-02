"""Two-level plan/result cache.

* L1 :class:`PlanCache` — maps a plan's canonical text to its optimised step
  list, so the optimizer (pushdown/merge) runs once per distinct query shape.
  Eviction uses **LFU** (least-frequently-used): the entry touched least often
  is discarded when the cache is full.
* L2 :class:`ResultCache` — maps ``(frame_id, plan_key)`` to the aggregated
  result DataFrame. Entries carry a **TTL**; expired entries are treated as
  misses and lazily evicted. Pass ``ttl=0`` (the default) for an unbounded
  lifetime, matching the previous behaviour.

Both are bounded and safe for concurrent use. The planner returns a *copy* of
the cached DataFrame so callers can mutate results (e.g. add a rank column)
without corrupting the cache.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict


class PlanCache:
    """LFU-bounded cache mapping plan text -> optimised steps.

    Eviction discards the least-frequently-used entry (ties broken by
    insertion order). Frequency is bumped on every :meth:`get` and on first
    :meth:`put`; for the OLAP planner this means repeatedly executed query
    shapes survive eviction under memory pressure.
    """

    def __init__(self, maxsize: int = 256) -> None:
        self._freq: OrderedDict[str, int] = OrderedDict()  # key -> touch count
        self._val: dict[str, object] = {}
        self._seq: dict[str, int] = {}  # key -> insertion order (tie-break)
        self._counter = 0
        self._max = maxsize
        self._lock = threading.Lock()

    def get(self, key: str):
        with self._lock:
            if key in self._freq:
                self._freq[key] += 1
                return self._val[key]
        return None

    def put(self, key: str, value) -> None:
        with self._lock:
            if key not in self._freq:
                self._seq[key] = self._counter
                self._counter += 1
            self._freq[key] = self._freq.get(key, 0) + 1
            self._val[key] = value
            while len(self._freq) > self._max:
                self._evict()

    def _evict(self) -> None:
        victim = min(self._freq, key=lambda k: (self._freq[k], self._seq[k]))
        self._freq.pop(victim)
        self._val.pop(victim, None)
        self._seq.pop(victim, None)

    def stats(self) -> dict:
        return {"size": len(self._freq), "max": self._max}


class ResultCache:
    """TTL-bounded cache mapping ``(frame_id, plan_key)`` -> result DataFrame.

    On :meth:`get`, an entry whose remaining TTL has elapsed is silently
    dropped and reported as a miss, forcing a recomputation on the next
    :meth:`put`. ``ttl <= 0`` disables expiry (entries live until evicted by
    the size bound).
    """

    def __init__(self, maxsize: int = 128, ttl: float = 0.0) -> None:
        self._exp: OrderedDict[str, float] = OrderedDict()  # key -> expiry ts
        self._val: dict[str, object] = {}
        self._max = maxsize
        self._ttl = float(ttl)
        self._lock = threading.Lock()
        self._hits = 0
        self._miss = 0

    @staticmethod
    def key(frame_id: str, plan_key: str) -> str:
        return f"{frame_id}::{hash(plan_key)}"

    def get(self, k: str):
        with self._lock:
            if k in self._exp:
                if self._ttl > 0 and time.monotonic() > self._exp[k]:
                    self._exp.pop(k)
                    self._val.pop(k, None)
                else:
                    self._hits += 1
                    return self._val[k]
            self._miss += 1
            return None

    def put(self, k: str, value) -> None:
        with self._lock:
            expiry = time.monotonic() + self._ttl if self._ttl > 0 else float("inf")
            self._exp[k] = expiry
            self._val[k] = value
            while len(self._exp) > self._max:
                old_k, _ = self._exp.popitem(last=False)
                self._val.pop(old_k, None)

    def stats(self) -> dict:
        total = self._hits + self._miss
        hit_rate = (self._hits / total) if total else 0.0
        return {
            "size": len(self._exp),
            "max": self._max,
            "ttl": self._ttl,
            "hits": self._hits,
            "miss": self._miss,
            "hit_rate": round(hit_rate, 3),
        }
