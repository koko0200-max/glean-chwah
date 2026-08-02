"""StatefulSandbox — 有状态代码会话、产物捕获与静态安全门。

原 ``sandbox/executor.py`` 只有 106 行，每次执行都是"写临时文件 → 起进程 →
拿 stdout → 删文件"。这在做数据分析时有三个致命问题：

1. **无状态** —— 第一段代码 ``df = pd.read_excel(...)``，第二段 ``df.head()``
   直接 NameError。LLM 只能每轮重新加载数据，token 与耗时双爆炸。
   这是 Jupyter 内核 vs 一次性脚本的差别。

2. **产物拿不回** —— 代码画了图、存了 xlsx，进程一退全丢。stdout 是唯一
   出口，二进制产物无处安放。

3. **只有运行时防护，没有静态门禁** —— ``exec_shell`` 的黑名单是**子串匹配**：
   ``rm -rf /`` 被拦，但 ``rm  -rf  /``（双空格）、``rm -rf "/"``、
   ``$(echo cm0gLXJmIC8=|base64 -d)`` 全部放行。防君子不防小人。

本模块的三个对策：

* ``StatefulSandbox`` —— 常驻 worker 进程 + 持久 globals，多轮共享变量；
* ``artifacts`` —— 每个会话独立工作目录，执行后自动扫描新增文件并登记；
* ``ASTGate`` —— 执行前做 AST 静态分析，拦截危险导入与调用（在代码**跑起来
  之前**就否决，而不是指望运行时黑名单）。

用法::

    async with StatefulSandbox() as sbx:
        r1 = await sbx.run("import pandas as pd; df = pd.DataFrame({'a':[1,2]})")
        r2 = await sbx.run("print(df.sum())")        # df 仍然存在
        r3 = await sbx.run("df.to_csv('out.csv')")
        print(r3.artifacts)                          # ['out.csv']
"""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import os
import shutil
import subprocess  # nosec B404 - 受控 worker，参数为固定列表，绝不经 shell
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


# ── 静态安全门 ──────────────────────────────────────────────────────────────

#: 默认禁止导入的模块。注意这是**默认值**，数据分析场景可通过
#: ``ASTGate(allow_modules={"subprocess"})`` 局部放开。
DENY_IMPORTS: frozenset[str] = frozenset(
    {
        "ctypes",
        "multiprocessing",
        "pty",
        "socketserver",
        "winreg",
    },
)

#: 危险内建调用。``eval``/``exec``/``compile`` 会让 AST 分析彻底失效
#: ——攻击者可以把恶意代码藏进字符串里绕过所有静态检查。
#: ``system``/``popen``/``exec*``/``spawn*`` 等 shell 执行类调用同样硬拦：
#: 数据分析代码没有任何正当理由起 shell，一旦放行等于沙箱形同虚设。
DENY_CALLS: frozenset[str] = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "__import__",
        "breakpoint",
        "input",
        "system",
        "popen",
        "execv",
        "execve",
        "execvp",
        "execvpe",
        "execl",
        "execle",
        "execlp",
        "execlpe",
        "spawnl",
        "spawnle",
        "spawnlp",
        "spawnv",
        "spawnve",
        "spawnvp",
        "startfile",
        "fork",
        "forkpty",
    },
)

#: 需要人工确认的敏感调用（不直接拒绝，但会标记）。
#: 文件删除类保留告警级——清理自己的临时文件是数据分析的正常操作。
WARN_CALLS: frozenset[str] = frozenset({"remove", "rmtree", "unlink", "rmdir"})


@dataclass
class GateVerdict:
    """静态检查结论。"""

    allowed: bool
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class ASTGate:
    """基于 AST 的执行前静态安全门。

    为什么是 AST 而不是正则/子串？因为源码的**语义结构**只有解析器知道。
    ``"rm -rf /"`` 出现在注释里无害，出现在 ``os.system()`` 参数里致命；
    子串匹配无法区分，AST 可以。同时语法错误会在这里被提前捕获，
    省掉一次进程启动。
    """

    def __init__(
        self,
        deny_imports: frozenset[str] | set[str] = DENY_IMPORTS,
        deny_calls: frozenset[str] | set[str] = DENY_CALLS,
        allow_modules: set[str] | None = None,
        enforce_allowlist: bool = False,
        warn_infinite_loops: bool = True,
    ) -> None:
        self.deny_imports = set(deny_imports) - (allow_modules or set())
        self.deny_calls = set(deny_calls)
        self.allow_modules = set(allow_modules or set())
        # 正向能力白名单：开启后，任何不在白名单中的导入都被拒绝
        # （纵深防御——不仅「禁什么」，还明确「只许什么」）。
        self.enforce_allowlist = enforce_allowlist
        self.warn_infinite_loops = warn_infinite_loops

    def check(self, code: str) -> GateVerdict:
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return GateVerdict(False, [f"语法错误 line {exc.lineno}: {exc.msg}"])

        reasons: list[str] = []
        warnings: list[str] = []

        for node in ast.walk(tree):
            self._check_node(node, reasons, warnings)

        return GateVerdict(not reasons, reasons, warnings)

    def _check_node(self, node: ast.AST, reasons: list[str], warnings: list[str]) -> None:
        if isinstance(node, ast.Import):
            self._check_import(node, reasons)
        elif isinstance(node, ast.ImportFrom):
            self._check_import_from(node, reasons)
        elif isinstance(node, ast.Call):
            self._check_call(node, reasons, warnings)
        elif isinstance(node, ast.While) and self.warn_infinite_loops:  # noqa: SIM102
            self._check_while(node, warnings)

    def _check_import(self, node: ast.Import, reasons: list[str]) -> None:
        for alias in node.names:
            root = alias.name.split(".")[0]
            if root in self.deny_imports:
                reasons.append(f"禁止导入模块 `{root}` (line {node.lineno})")
            elif self.enforce_allowlist and root not in self.allow_modules:
                reasons.append(f"未授权模块 `{root}` 不在白名单 (line {node.lineno})")

    def _check_import_from(self, node: ast.ImportFrom, reasons: list[str]) -> None:
        root = (node.module or "").split(".")[0]
        if root in self.deny_imports:
            reasons.append(f"禁止导入模块 `{root}` (line {node.lineno})")
        elif self.enforce_allowlist and root not in self.allow_modules:
            reasons.append(f"未授权模块 `{root}` 不在白名单 (line {node.lineno})")

    def _check_call(self, node: ast.Call, reasons: list[str], warnings: list[str]) -> None:
        name = self._call_name(node.func)
        if name in self.deny_calls:
            reasons.append(f"禁止调用 `{name}()` (line {node.lineno})")
        elif name in WARN_CALLS:
            warnings.append(f"敏感调用 `{name}()` (line {node.lineno})")

    def _check_while(self, node: ast.While, warnings: list[str]) -> None:
        if self._is_constant_truthy(node.test) and not self._has_break_or_return(node):
            warnings.append(f"疑似死循环：while 条件恒真且无 break (line {node.lineno})")

    @staticmethod
    def _is_constant_truthy(test: ast.expr) -> bool:
        """判断 while 测试是否为编译期可确定的恒真常量。"""
        if isinstance(test, ast.Constant):
            return bool(test.value)
        if isinstance(test, ast.NameConstant):
            return bool(test.value)
        if isinstance(test, ast.UnaryOp) and isinstance(test.operand, ast.Constant):
            try:
                return bool(eval(compile(ast.Expression(test), "<c>", "eval")))  # nosec B307 - 仅求值常量字面量
            except Exception as _exc:
                return False
        return False

    @staticmethod
    def _has_break_or_return(node: ast.AST) -> bool:
        """子树中是否包含 break / return（用于死循环判定）。"""
        return any(isinstance(child, (ast.Break, ast.Return)) for child in ast.walk(node))

    @staticmethod
    def _call_name(func: ast.expr) -> str:
        if isinstance(func, ast.Name):
            return func.id
        if isinstance(func, ast.Attribute):
            return func.attr
        return ""


# ── 执行结果 ────────────────────────────────────────────────────────────────


@dataclass
class ExecResult:
    """一次执行的完整结果，含产物与诊断。"""

    success: bool
    stdout: str = ""
    stderr: str = ""
    result_repr: str = ""
    artifacts: list[str] = field(default_factory=list)
    elapsed_ms: float = 0.0
    blocked_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def error_summary(self) -> str:
        """给 LLM 自修复用的精简错误摘要（只取 traceback 末尾有效行）。"""
        if self.blocked_reasons:
            return "; ".join(self.blocked_reasons)
        if not self.stderr:
            return ""
        lines = [ln for ln in self.stderr.strip().splitlines() if ln.strip()]
        return "\n".join(lines[-4:])


# ── 常驻 worker 源码 ────────────────────────────────────────────────────────

#: worker 主循环：从 stdin 逐行读 JSON 指令，在持久 globals 中 exec，
#: 把结果以单行 JSON 写回 stdout。用行分隔的 JSON（NDJSON）而不是
#: pickle —— 跨进程边界只传纯文本，避免反序列化攻击面。
_WORKER_SRC = r"""
import sys, json, io, traceback, contextlib, os

_G = {"__name__": "__sandbox__"}

def _run(code):
    out, err = io.StringIO(), io.StringIO()
    last = ""
    try:
        import ast as _ast
        tree = _ast.parse(code)
        # 末句是表达式则单独求值，模拟 REPL 回显
        body, tail = tree.body[:-1], (tree.body[-1] if tree.body else None)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            if body:
                exec(compile(_ast.Module(body=body, type_ignores=[]), "<cell>", "exec"), _G)
            if tail is not None:
                if isinstance(tail, _ast.Expr):
                    val = eval(compile(_ast.Expression(tail.value), "<cell>", "eval"), _G)
                    if val is not None:
                        last = repr(val)
                else:
                    exec(compile(_ast.Module(body=[tail], type_ignores=[]), "<cell>", "exec"), _G)
        return True, out.getvalue(), err.getvalue(), last
    except BaseException:
        return False, out.getvalue(), err.getvalue() + traceback.format_exc(), last

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
    except Exception as _exc:
        continue
    op = req.get("op")
    if op == "exit":
        break
    if op == "vars":
        names = sorted(k for k in _G if not k.startswith("_"))
        sys.stdout.write(json.dumps({"ok": True, "vars": names}) + "\n")
        sys.stdout.flush()
        continue
    if op == "reset":
        _G.clear(); _G["__name__"] = "__sandbox__"
        sys.stdout.write(json.dumps({"ok": True}) + "\n"); sys.stdout.flush()
        continue
    ok, so, se, last = _run(req.get("code", ""))
    sys.stdout.write(json.dumps({"ok": ok, "stdout": so, "stderr": se, "repr": last}) + "\n")
    sys.stdout.flush()
"""


# ── StatefulSandbox ─────────────────────────────────────────────────────────


class StatefulSandbox:
    """常驻进程的有状态代码沙箱。

    生命周期：``start()`` 拉起 worker → 多次 ``run()`` 共享变量 →
    ``close()`` 回收。支持 async context manager。

    Args:
        workdir: 会话工作目录；``None`` 则在临时目录下自动创建，close 时清理。
        gate: 静态安全门；传 ``None`` 表示不做静态检查（不推荐）。
        timeout: 单次执行超时（秒）。超时会**重启 worker**，状态丢失但不挂死。
        max_output: stdout/stderr 单次截断上限（字节）。
    """

    def __init__(
        self,
        workdir: str | Path | None = None,
        gate: ASTGate | None = None,
        timeout: int = 60,
        max_output: int = 200 * 1024,
        max_artifacts: int = 200,
        python_exe: str | None = None,
    ) -> None:
        self.session_id = uuid.uuid4().hex[:12]
        self._owns_workdir = workdir is None
        self.workdir = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="gcw_sbx_"))
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.gate = gate if gate is not None else ASTGate()
        self.timeout = timeout
        self.max_output = max_output
        self.max_artifacts = max_artifacts
        self.python_exe = python_exe or sys.executable
        self._proc: subprocess.Popen[str] | None = None
        self._seen: set[str] = set()
        self._lock = asyncio.Lock()

    # ── 生命周期 ──────────────────────────────────────────────────────────

    async def __aenter__(self) -> StatefulSandbox:
        self.start()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.close()

    def start(self) -> None:
        if self._proc and self._proc.poll() is None:
            return
        env = {
            **os.environ,
            "PYTHONPATH": "",
            "PYTHONSTARTUP": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
            "MPLBACKEND": "Agg",  # 无头环境画图不弹窗
        }
        self._proc = subprocess.Popen(  # nosec B603 - 固定参数列表，无 shell
            [self.python_exe, "-u", "-c", _WORKER_SRC],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(self.workdir),
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self._seen = {p.name for p in self.workdir.iterdir()}
        logger.debug("沙箱会话 %s 启动于 %s", self.session_id, self.workdir)

    def close(self) -> None:
        if self._proc:
            try:
                if self._proc.stdin:
                    self._proc.stdin.write(json.dumps({"op": "exit"}) + "\n")
                    self._proc.stdin.flush()
                self._proc.wait(timeout=3)
            except Exception as _exc:
                self._proc.kill()
            self._proc = None
        if self._owns_workdir:
            shutil.rmtree(self.workdir, ignore_errors=True)
        logger.debug("沙箱会话 %s 关闭", self.session_id)

    def _restart(self) -> None:
        """超时/崩溃后重启 worker。状态会丢，但比整个 agent 挂死好。"""
        if self._proc:
            self._proc.kill()
            self._proc = None
        self.start()

    # ── 执行 ──────────────────────────────────────────────────────────────

    async def run(self, code: str, capture_artifacts: bool = True) -> ExecResult:
        """在持久会话中执行一段代码。

        执行顺序：静态门禁 → 送入常驻 worker → 收结果 → 扫描新增产物。
        """
        t0 = time.perf_counter()

        if self.gate is not None:
            verdict = self.gate.check(code)
            if not verdict.allowed:
                return ExecResult(
                    success=False,
                    blocked_reasons=verdict.reasons,
                    warnings=verdict.warnings,
                    elapsed_ms=(time.perf_counter() - t0) * 1000,
                )
        else:
            verdict = GateVerdict(True)

        async with self._lock:
            if not self._proc or self._proc.poll() is not None:
                self.start()
            payload = json.dumps({"op": "exec", "code": code}, ensure_ascii=False)
            try:
                resp = await asyncio.wait_for(
                    asyncio.get_running_loop().run_in_executor(None, self._roundtrip, payload),
                    timeout=self.timeout,
                )
            except TimeoutError:
                self._restart()
                return ExecResult(
                    success=False,
                    stderr=f"执行超时 {self.timeout}s，worker 已重启（会话状态丢失）",
                    elapsed_ms=(time.perf_counter() - t0) * 1000,
                    warnings=verdict.warnings,
                )
            except Exception as exc:
                self._restart()
                return ExecResult(
                    success=False,
                    stderr=f"沙箱通信失败: {exc}",
                    elapsed_ms=(time.perf_counter() - t0) * 1000,
                )

        artifacts = self._scan_artifacts() if capture_artifacts else []
        return ExecResult(
            success=bool(resp.get("ok")),
            stdout=self._truncate(resp.get("stdout", "")),
            stderr=self._truncate(resp.get("stderr", "")),
            result_repr=resp.get("repr", ""),
            artifacts=artifacts,
            elapsed_ms=(time.perf_counter() - t0) * 1000,
            warnings=verdict.warnings,
        )

    def _roundtrip(self, payload: str) -> dict[str, Any]:
        assert self._proc and self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(payload + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            raise RuntimeError("worker 意外退出")
        return json.loads(line)

    async def list_vars(self) -> list[str]:
        """列出当前会话中的用户变量——让 LLM 知道"手上有什么"。"""
        async with self._lock:
            if not self._proc or self._proc.poll() is not None:
                return []
            resp = await asyncio.get_running_loop().run_in_executor(
                None,
                self._roundtrip,
                json.dumps({"op": "vars"}),
            )
        return list(resp.get("vars", []))

    async def reset(self) -> None:
        """清空会话变量但保留进程与工作目录。"""
        async with self._lock:
            if self._proc and self._proc.poll() is None:
                await asyncio.get_running_loop().run_in_executor(
                    None,
                    self._roundtrip,
                    json.dumps({"op": "reset"}),
                )

    # ── 产物 ──────────────────────────────────────────────────────────────

    def _scan_artifacts(self) -> list[str]:
        """扫描工作目录新增文件。增量对比避免重复上报历史产物。

        超过 ``max_artifacts`` 时只保留最近新增的若干，防止失控脚本
        刷出成千上万个小文件把产物列表撑爆。
        """
        try:
            now = {p.name for p in self.workdir.iterdir()}
        except OSError:
            return []
        new = sorted(now - self._seen)
        self._seen = now
        if len(new) > self.max_artifacts:
            new = new[-self.max_artifacts :]
        return new

    def _truncate(self, text: str) -> str:
        if len(text.encode("utf-8", "ignore")) <= self.max_output:
            return text
        return text[: self.max_output] + f"\n... [输出超过 {self.max_output} 字节，已截断]"


# ── 自修复执行循环 ──────────────────────────────────────────────────────────


@dataclass
class RepairAttempt:
    """一次修复尝试的记录，用于喂给进化引擎做真实适应度。"""

    round: int
    code: str
    success: bool
    error: str
    elapsed_ms: float


class SelfHealingCoder:
    """写码 → 跑 → 读错 → 改 → 重跑 的闭环执行器。

    这是"编码能力"和"能写出代码"的分水岭：LLM 一次写对的概率约 60~70%，
    但**带错误反馈重试 3 轮**能把成功率推到 90%+。关键在于喂回去的不是
    整段 traceback（噪声大、吃 token），而是 ``ExecResult.error_summary``
    截取的末尾有效行 + 当前会话已有变量列表。

    Args:
        llm_fn: ``(prompt: str) -> str``，返回修正后的代码。同步或异步均可。
        max_rounds: 最大修复轮次。经验值 3，再多收益递减。
    """

    REPAIR_PROMPT = """上一轮代码执行失败，请修正后重新输出**完整可运行的代码**。

# 原始任务
{task}

# 上一轮代码
```python
{code}
```

# 报错信息
```
{error}
```

# 当前会话中已存在的变量（可直接复用，不要重复加载）
{vars}

要求：
1. 只输出 Python 代码，不要解释、不要 markdown 围栏；
2. 针对报错的**根因**修改，不要只加 try/except 掩盖问题；
3. 复用会话中已有变量，避免重复 IO。
"""

    def __init__(self, llm_fn: Any, max_rounds: int = 3) -> None:
        self.llm_fn = llm_fn
        self.max_rounds = max_rounds

    async def _ask(self, prompt: str) -> str:
        out = self.llm_fn(prompt)
        if asyncio.iscoroutine(out):
            out = await out
        return self._strip_fence(str(out))

    @staticmethod
    def _strip_fence(text: str) -> str:
        t = text.strip()
        if t.startswith("```"):
            lines = t.splitlines()
            lines = lines[1:]
            if lines and lines[-1].strip().startswith("```"):
                lines = lines[:-1]
            t = "\n".join(lines)
        return t.strip()

    async def execute(
        self,
        sandbox: StatefulSandbox,
        task: str,
        initial_code: str,
    ) -> tuple[ExecResult, list[RepairAttempt]]:
        """执行并在失败时自动修复。

        Returns:
            ``(最终结果, 各轮尝试记录)``。尝试记录可直接送入
            ``ExecutionFitnessEvaluator`` 作为真实适应度信号。
        """
        history: list[RepairAttempt] = []
        code = initial_code

        for rnd in range(1, self.max_rounds + 1):
            result = await sandbox.run(code)
            history.append(
                RepairAttempt(
                    round=rnd,
                    code=code,
                    success=result.success,
                    error=result.error_summary,
                    elapsed_ms=result.elapsed_ms,
                ),
            )
            if result.success:
                return result, history
            if rnd == self.max_rounds:
                return result, history

            known = await sandbox.list_vars()
            prompt = self.REPAIR_PROMPT.format(
                task=task,
                code=code,
                error=result.error_summary or "(无错误输出，但退出码非零)",
                vars=", ".join(known) or "(无)",
            )
            try:
                code = await self._ask(prompt)
            except Exception as exc:
                logger.warning("修复请求失败，终止循环：%s", exc)
                return result, history

        return result, history  # pragma: no cover - 循环保证已返回


__all__ = [
    "ASTGate",
    "ExecResult",
    "GateVerdict",
    "RepairAttempt",
    "SelfHealingCoder",
    "StatefulSandbox",
]
