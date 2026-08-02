"""SelfHealingSQL 反馈闭环测试：把真实执行结果回灌语义层 / 回调。

覆盖：
  T1 成功执行 → context_layer.remember_success 被调用，且 recall 可召回
  T2 失败执行 → context_layer.record_failure 被调用，且 recall 不召回负例
  T3 feedback_fn 在成功时被调用
  T4 feedback_fn 优先于 context_layer（两者都传时只走回调）
  T5 回归：成功运行返回 ok + 行
  T6 回归：失败运行返回 ok=False + reason
"""

import shutil
import sys
import tempfile
import time
import types
from contextlib import contextmanager
from pathlib import Path

# ── 包自举桩（绕过顶层 __init__ 的 dotenv 依赖）──────────────────────────────
_P = Path(__file__).resolve().parent
_root = _P.parent
for _pkg, _pth in (
    ("gleanchwah", str(_root)),
    ("gleanchwah.engine", str(_P)),
):
    _m = sys.modules.setdefault(_pkg, types.ModuleType(_pkg))  # noqa: F821
    _m.__path__ = [_pth]

import sqlite3  # noqa: E402

from gleanchwah.engine.context_layer import SemanticContextLayer  # noqa: E402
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


def _mk_db():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE sales (region TEXT, amount REAL)")
    conn.execute("INSERT INTO sales VALUES ('华东', 100), ('华东', 50), ('华南', 80)")
    conn.commit()
    return conn


# ── T1 成功 → remember_success，且可召回 ────────────────────────────────────
with _tmpdir() as d:
    cl = SemanticContextLayer(d)
    good = "SELECT region, SUM(amount) AS total FROM sales GROUP BY region"
    healer = SelfHealingSQL(llm_fn=lambda p: good, context_layer=cl)
    out = healer.run("各基地发货量", conn=_mk_db())
    _sv(out.ok, "T1 成功运行返回 ok=True")
    _sv(cl.stats()["success"] >= 1, "T1 成功执行后 success 计数 +1")
    rec = cl.recall_similar("各基地发货量")
    _sv(len(rec) >= 1 and "FROM sales" in rec[0]["sql"], "T1 成功 SQL 可被 recall 召回（闭环成立）")

# ── T2 失败 → record_failure，且 recall 不召回负例 ──────────────────────────
with _tmpdir() as d:
    cl = SemanticContextLayer(d)
    bad = "SELECT ghost FROM sales"
    healer = SelfHealingSQL(llm_fn=lambda p: bad, max_rounds=2, context_layer=cl)
    out = healer.run("各基地发货量", conn=_mk_db())
    _sv(not out.ok, "T2 失败运行返回 ok=False")
    _sv(cl.stats()["failure"] >= 1, "T2 失败执行后 failure 计数 +1")
    _sv(cl.recall_similar("各基地发货量") == [], "T2 失败负例不被 recall 污染 few-shot")

# ── T3 feedback_fn 在成功时被调用 ──────────────────────────────────────────
captured = []
fn = lambda q, sql, s: captured.append((q, sql, s))  # noqa: E731
healer = SelfHealingSQL(llm_fn=lambda p: "SELECT region FROM sales", feedback_fn=fn)
out = healer.run("某问题", conn=_mk_db())
_sv(out.ok and len(captured) == 1, "T3 成功时 feedback_fn 被调用 1 次")
_sv(captured and captured[0][2] is True, "T3 feedback_fn 收到 success=True")

# ── T4 feedback_fn 优先于 context_layer ────────────────────────────────────
with _tmpdir() as d:
    cl = SemanticContextLayer(d)
    captured2 = []
    fn2 = lambda q, sql, s: captured2.append((q, sql, s))  # noqa: E731
    healer = SelfHealingSQL(
        llm_fn=lambda p: "SELECT region FROM sales",
        context_layer=cl,
        feedback_fn=fn2,
    )
    healer.run("另一问题", conn=_mk_db())
    _sv(len(captured2) == 1, "T4 两者都传时仅回调被触发")
    _sv(cl.stats()["success"] == 0, "T4 context_layer 未被写入（回调优先）")

# ── T5/T6 回归：成功/失败基本行为不破坏 ──────────────────────────────────
conn = _mk_db()
good_out = SelfHealingSQL(llm_fn=lambda p: "SELECT region, amount FROM sales").run("q", conn=conn)
_sv(good_out.ok and good_out.rows is not None and len(good_out.rows) == 3, "T5 回归：成功返回 3 行")

conn2 = _mk_db()
bad_out = SelfHealingSQL(llm_fn=lambda p: "SELECT nope FROM sales", max_rounds=2).run(
    "q", conn=conn2
)
_sv(not bad_out.ok and bad_out.reason, "T6 回归：失败返回 ok=False 且带 reason")

print(f"\n===== _selfhealing_test : OK={ok} FAIL={fail} =====")
raise SystemExit(1 if fail else 0)
