"""FeedbackCircuitBreaker 状态机 + SelfHealingSQL 集成测试。

覆盖：
  T1 CLOSED → 失败率越界 → OPEN（且 trips 计数）
  T2 OPEN → 累计观察 → HALF_OPEN → 连续成功 → CLOSED
  T3 HALF_OPEN 中遇失败 → 回 OPEN
  T4 allow_feedback 在 OPEN 时为 False
  T5 集成：breaker 已 OPEN 时，成功执行也不写语义层（熔断拦截）
  T6 集成：breaker 恢复 HALF_OPEN 后，成功执行正常写入（自动恢复）
"""

import shutil
import sys
import tempfile
import time
import types
from contextlib import contextmanager
from pathlib import Path

_P = Path(__file__).resolve().parent
_root = _P.parent
for _pkg, _pth in (
    ("gleanchwah", str(_root)),
    ("gleanchwah.engine", str(_P)),
):
    _m = sys.modules.setdefault(_pkg, types.ModuleType(_pkg))
    _m.__path__ = [_pth]

import sqlite3  # noqa: E402

from gleanchwah.engine.context_layer import SemanticContextLayer  # noqa: E402
from gleanchwah.engine.feedback_guard import FeedbackCircuitBreaker  # noqa: E402
from gleanchwah.engine.self_healing_sql import SelfHealingSQL  # noqa: E402


@contextmanager
def _tmpdir():
    d = tempfile.mkdtemp(prefix="cl_test_")
    try:
        yield d
    finally:
        for _ in range(5):
            try:
                shutil.rmtree(d)
                break
            except (PermissionError, OSError):
                time.sleep(0.05)


def _mk_db():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE sales (region TEXT, amount REAL)")
    conn.commit()
    return conn


ok = 0
fail = 0


def _sv(cond, msg):
    global ok, fail
    if cond:
        ok += 1
        print(f"[OK]   {msg}")
    else:
        fail += 1
        print(f"[FAIL] {msg}")


# ── T1 CLOSED → OPEN ───────────────────────────────────────────────────────
b = FeedbackCircuitBreaker(
    window=10, failure_threshold=0.5, min_samples=3, half_open_after=3, half_open_success=2
)
for _ in range(3):
    b.observe(False)
_sv(b.state == FeedbackCircuitBreaker.OPEN, "T1 连续失败越阈值 → OPEN")
_sv(b.trips == 1, "T1 trips 计数 +1")
_sv(b.failure_rate() == 1.0, "T1 失败率=1.0")

# ── T2 OPEN → HALF_OPEN → CLOSED ──────────────────────────────────────────
for _ in range(3):  # 累计观察达到 half_open_after(3) → HALF_OPEN
    b.observe(True)
_sv(b.state == FeedbackCircuitBreaker.HALF_OPEN, "T2 累计观察后 → HALF_OPEN")
for _ in range(2):  # 连续成功达 half_open_success(2) → CLOSED
    b.observe(True)
_sv(b.state == FeedbackCircuitBreaker.CLOSED, "T2 连续成功 → CLOSED（自动恢复）")

# ── T3 HALF_OPEN 遇失败 → OPEN ───────────────────────────────────────────
b2 = FeedbackCircuitBreaker(
    window=10, failure_threshold=0.5, min_samples=2, half_open_after=2, half_open_success=2
)
b2.observe(False)
b2.observe(False)  # → OPEN
b2.observe(False)
b2.observe(False)  # 观察满 2 → HALF_OPEN
_sv(b2.state == FeedbackCircuitBreaker.HALF_OPEN, "T3 进入 HALF_OPEN")
b2.observe(True)  # half_success=1
b2.observe(False)  # 失败 → 回 OPEN
_sv(b2.state == FeedbackCircuitBreaker.OPEN, "T3 HALF_OPEN 中失败 → 回 OPEN")

# ── T4 allow_feedback 语义 ────────────────────────────────────────────────
_sv(not b2.allow_feedback(), "T4 OPEN 时 allow_feedback=False")
_sv(b.allow_feedback(), "T4 CLOSED 时 allow_feedback=True")

# ── T5/T6 集成：熔断拦截写回 + 自动恢复 ──────────────────────────────────
brk = FeedbackCircuitBreaker(
    window=4, failure_threshold=0.5, min_samples=2, half_open_after=2, half_open_success=2
)
brk.observe(False)
brk.observe(False)  # 预置 OPEN
_sv(brk.state == FeedbackCircuitBreaker.OPEN, "T5 预置 breaker 为 OPEN")

with _tmpdir() as d:
    cl = SemanticContextLayer(d)
    good = "SELECT region, amount FROM sales"
    healer = SelfHealingSQL(llm_fn=lambda p: good, context_layer=cl, breaker=brk)
    out = healer.run("某问题", conn=_mk_db())
    _sv(out.ok, "T5 成功执行仍返回 ok=True")
    _sv(cl.stats()["success"] == 0, "T5 OPEN 时回灌被熔断拦截（语义层未写入）")

    # 手动推进 breaker 至 HALF_OPEN（再观察 1 次达 half_open_after=2）
    brk.observe(False)
    _sv(brk.state == FeedbackCircuitBreaker.HALF_OPEN, "T6 breaker 恢复为 HALF_OPEN")
    out2 = healer.run("另一问题", conn=_mk_db())
    _sv(out2.ok, "T6 HALF_OPEN 下成功执行")
    _sv(cl.stats()["success"] == 1, "T6 恢复后回灌正常写入（自动恢复）")

print(f"\n===== _feedback_guard_test : OK={ok} FAIL={fail} =====")
raise SystemExit(1 if fail else 0)
