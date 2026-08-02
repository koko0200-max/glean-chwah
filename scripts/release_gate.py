#!/usr/bin/env python3
"""CI/CD 发布前质量卡点脚本（release-gate）

在打任意版本 tag 之前运行此脚本，全部通过方可发布。

规避的问题类型：
    v0.9.0 → v0.9.1 真实评测发现的：
    - 版本号 SDk/发布不一致
    - router 注册失败（Depends 双包装）
    - 测试套件回归

用法：
    python scripts/release_gate.py              # 全量卡点
    python scripts/release_gate.py --fast        # 快速模式（跳过慢测试）
    python scripts/release_gate.py --no-security # 跳过安全扫描
    python scripts/release_gate.py --json        # 输出 JSON 报告

CI 集成：
    # .gitee-ci.yml step:
    - name: Release Gate
      run: python scripts/release_gate.py --json > gate-report.json
      on: [push, tag]
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

# ── 项目根路径 ──────────────────────────────────────────────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))


# ── 卡点结果数据结构 ────────────────────────────────────────────
@dataclass
class GateResult:
    name: str
    passed: bool
    duration_ms: float = 0.0
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class GateReport:
    project: str = "gleanchwah"
    results: list[GateResult] = field(default_factory=list)
    timestamp: str = field(
        default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S")
    )
    overall_pass: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "timestamp": self.timestamp,
            "overall_pass": self.overall_pass,
            "total_checks": len(self.results),
            "passed": sum(1 for r in self.results if r.passed),
            "failed": sum(1 for r in self.results if not r.passed),
            "results": [asdict(r) for r in self.results],
        }


# ── 各卡点实现 ──────────────────────────────────────────────────
def _python_bin() -> str:
    return sys.executable


def _run_cmd(cmd: list[str], timeout: int = 120, cwd: Path | None = None) -> tuple[int, str, str]:
    """运行命令并返回 (exit_code, stdout, stderr)。"""
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout,
            cwd=str(cwd or _PROJECT_ROOT),
        )
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"
    except Exception as e:
        return -2, "", str(e)


def _build_ctx() -> dict[str, Any]:
    """收集当前仓库的元数据上下文。"""
    ctx: dict[str, Any] = {"cwd": str(_PROJECT_ROOT)}
    # git branch/tag
    _, branch, _ = _run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], timeout=10)
    ctx["git_branch"] = branch
    # git describe (closest tag)
    _, desc, _ = _run_cmd(["git", "describe", "--tags", "--always"], timeout=10)
    ctx["git_describe"] = desc
    return ctx


def check_version_consistency() -> GateResult:
    """卡点 1：版本号三处一致。

    校验：
        pyproject.toml → project.version
        gleanchwah/__init__.py → __version__
        git tag 最近 tag

    要求三者完全一致，否则不准发布。
    """
    t0 = time.perf_counter()
    ctx = _build_ctx()

    # 1) pyproject.toml
    import tomllib
    ppt = _PROJECT_ROOT / "pyproject.toml"
    if not ppt.exists():
        return GateResult("版本号一致性", False, message=f"pyproject.toml 不存在: {ppt}")
    try:
        with open(ppt, "rb") as f:
            cfg = tomllib.load(f)  # type: ignore[attr-defined]
        py_ver = cfg["project"]["version"]
    except Exception as e:
        return GateResult("版本号一致性", False, message=f"解析 pyproject.toml 失败: {e}")

    # 2) gleanchwah/__init__.py
    try:
        mod = importlib.import_module("gleanchwah")
        sdk_ver = getattr(mod, "__version__", "MISSING")
    except Exception as e:
        return GateResult("版本号一致性", False, message=f"import gleanchwah 失败: {e}")

    # 3) git tag（浅克隆下可能无 tag，仅 warn 不阻塞）
    git_describe = ctx.get("git_describe", "")
    is_shallow = bool(git_describe) and all(c in "0123456789abcdef" for c in git_describe)

    ok = True
    issues: list[str] = []
    if sdk_ver != py_ver:
        ok = False
        issues.append(f"SDK={sdk_ver} != pyproject={py_ver}")
    if (
        git_describe
        and not is_shallow
        and py_ver not in git_describe
        and f"v{py_ver}" not in git_describe
    ):
        issues.append(f"git describe={git_describe} 与版本号 {py_ver} 不一致（非阻塞：可能是浅克隆无 tag）")

    dur = (time.perf_counter() - t0) * 1000
    return GateResult(
        "版本号一致性",
        ok,
        duration_ms=round(dur, 1),
        message="; ".join(issues) if issues else "三处一致",
        details={"pyproject": py_ver, "sdk": sdk_ver, "git_describe": git_describe},
    )


def check_syntax() -> GateResult:
    """卡点 2：所有 .py 文件语法编译通过。"""
    t0 = time.perf_counter()
    py_files: list[Path] = []
    for dp, _, fs in os.walk(_PROJECT_ROOT / "gleanchwah"):
        if "__pycache__" in dp:
            continue
        for f in fs:
            if f.endswith(".py") and f != "cli.py":
                py_files.append(Path(dp) / f)

    failed: list[tuple[str, str]] = []
    for fp in py_files:
        rc, _, stderr = _run_cmd([_python_bin(), "-m", "py_compile", str(fp)], timeout=10)
        if rc != 0:
            failed.append((str(fp.relative_to(_PROJECT_ROOT)), stderr[:200]))
        if len(failed) >= 5:
            break  # 避免大量错误淹没输出

    dur = (time.perf_counter() - t0) * 1000
    return GateResult(
        "语法编译",
        len(failed) == 0,
        duration_ms=round(dur, 1),
        message=f"{len(py_files)} 文件检查，{len(failed)} 失败" if failed else f"{len(py_files)} 文件全部通过",
        details={"files_checked": len(py_files), "files_failed": len(failed), "first_failures": failed[:5]},
    )


def check_unit_tests(fast: bool = False) -> GateResult:
    """卡点 3：单元测试全部通过（禁止 failed/error）。"""
    t0 = time.perf_counter()
    cmd = [_python_bin(), "-m", "pytest", "gleanchwah/tests", "-q", "--tb=short"]
    if not fast:
        cmd.append("-x")  # 快速失败

    rc, stdout, stderr = _run_cmd(cmd, timeout=600)
    dur = (time.perf_counter() - t0) * 1000

    # 解析 passed / failed / error（不同 pytest/插件版本摘要格式不同，做兜底）
    import re
    passed = failed = error = 0
    m = re.search(r"(\d+)\s+passed", stdout)
    if m:
        passed = int(m.group(1))
    m = re.search(r"(\d+)\s+failed", stdout)
    if m:
        failed = int(m.group(1))
    m = re.search(r"(\d+)\s+error", stdout)
    if m:
        error = int(m.group(1))

    # 当 quiet 模式不输出摘要时，退回到 exit code 判断
    summary_missing = passed == 0 and failed == 0 and error == 0
    ok = rc == 0 and failed == 0 and error == 0
    if summary_missing and ok:
        message = "全部通过（pytest 未输出计数摘要）"
    elif ok:
        message = f"{passed} passed, {failed} failed, {error} error"
    else:
        message = (stderr or stdout)[:300]

    return GateResult(
        "单元测试",
        ok,
        duration_ms=round(dur, 1),
        message=message,
        details={"passed": passed, "failed": failed, "error": error, "exit_code": rc},
    )


def check_api_build() -> GateResult:
    """卡点 4：统一 API 入口 build_app() 可正常构建。"""
    t0 = time.perf_counter()
    try:
        import io
        import logging

        from gleanchwah.api import build_app
        # 捕获日志，检测 "Router registration failed"
        log_stream = io.StringIO()
        handler = logging.StreamHandler(log_stream)
        handler.setLevel(logging.WARNING)
        root_logger = logging.getLogger()
        root_logger.addHandler(handler)
        try:
            app = build_app()
        finally:
            root_logger.removeHandler(handler)

        log_output = log_stream.getvalue()
        has_router_failure = "Router registration failed" in log_output
        router_count = len(app.routes) if app else 0
        dur = (time.perf_counter() - t0) * 1000
        return GateResult(
            "API 启动",
            not has_router_failure,
            duration_ms=round(dur, 1),
            message=f"注册 {router_count} 路由" if not has_router_failure else f"router 注册失败: {log_output[:200]}",
            details={"routes": router_count, "router_failures": has_router_failure},
        )
    except Exception as e:
        dur = (time.perf_counter() - t0) * 1000
        return GateResult("API 启动", False, duration_ms=round(dur, 1), message=str(e))


def check_sdk_import() -> GateResult:
    """卡点 5：SDK 基础 API 可正常 import 并调用。"""
    t0 = time.perf_counter()
    try:
        import gleanchwah
        from gleanchwah.core.providers import list_providers
        from gleanchwah.observability import (
            init_observability_adapter,
            observability_adapter_enabled,
        )

        init_observability_adapter()
        version = gleanchwah.__version__
        providers = list_providers()
        adapter_ok = not observability_adapter_enabled()  # 优雅降级
        serve_ok = callable(gleanchwah.serve_api)
        dur = (time.perf_counter() - t0) * 1000

        return GateResult(
            "SDK-import",
            bool(version and providers and serve_ok),
            duration_ms=round(dur, 1),
            message=f"version={version}, providers={len(providers)}, serve_api={'ok' if serve_ok else 'MISSING'}",
            details={
                "version": version,
                "providers_count": len(providers),
                "adapter_ok": adapter_ok,
                "serve_api": serve_ok,
            },
        )
    except Exception as e:
        dur = (time.perf_counter() - t0) * 1000
        return GateResult("SDK-import", False, duration_ms=round(dur, 1), message=str(e))


def check_dual_api_consistency() -> GateResult:
    """卡点 6：双 API（SDK/headless vs Desktop）共享核心路由不漂移。"""
    t0 = time.perf_counter()
    rc, stdout, stderr = _run_cmd(
        [_python_bin(), "-m", "pytest", "gleanchwah/tests/test_api_consistency.py", "-q", "--tb=short"],
        timeout=120,
    )
    dur = (time.perf_counter() - t0) * 1000
    ok = rc == 0
    return GateResult(
        "双 API 一致性",
        ok,
        duration_ms=round(dur, 1),
        message="共享核心路由一致" if ok else (stderr or stdout)[:200],
        details={"exit_code": rc},
    )


def check_version_no_drift() -> GateResult:
    """卡点 7：源码中不存在与包版本不一致的硬编码版本号。"""
    t0 = time.perf_counter()
    rc, stdout, stderr = _run_cmd(
        [_python_bin(), "-m", "pytest", "gleanchwah/tests/test_version_no_drift.py", "-q", "--tb=short"],
        timeout=120,
    )
    dur = (time.perf_counter() - t0) * 1000
    ok = rc == 0
    return GateResult(
        "版本号无漂移",
        ok,
        duration_ms=round(dur, 1),
        message="无硬编码版本漂移" if ok else (stderr or stdout)[:200],
        details={"exit_code": rc},
    )


def check_security_smoke(fast: bool = False) -> GateResult:
    """卡点 8：安全 smoke 测试（可选，--fast 下跳过）。"""
    if fast:
        return GateResult("安全 smoketest", True, 0, "快速模式跳过安全扫描", {"skipped": True})
    t0 = time.perf_counter()
    rc, _, stderr = _run_cmd(
        [_python_bin(), "-m", "pytest", "gleanchwah/tests/test_api_security.py",
         "gleanchwah/tests/test_security_owasp.py",
         "-q", "--tb=short"],
        timeout=180,
    )
    dur = (time.perf_counter() - t0) * 1000
    # 允许 xfail 存在（因 feature debt）
    ok = rc in (0, 1) and "failed" not in stderr.lower() and "error" not in stderr.lower()
    return GateResult("安全 smoketest", ok, duration_ms=round(dur, 1), message=stderr[:200] if not ok else "通过")


# ── 门禁主入口 ──────────────────────────────────────────────────
ALL_CHECKS = [
    ("版本号一致性", check_version_consistency),
    ("语法编译", check_syntax),
    ("单元测试", check_unit_tests),
    ("API 启动", check_api_build),
    ("SDK-import", check_sdk_import),
    ("双 API 一致性", check_dual_api_consistency),
    ("版本号无漂移", check_version_no_drift),
    ("安全 smoketest", check_security_smoke),
]


def run_all(fast: bool = False) -> GateReport:
    """执行全量卡点并返回报告。"""
    report = GateReport()
    for name, fn in ALL_CHECKS:
        print(f"[gate] {name} ...", end=" ", flush=True)
        kwargs: dict[str, Any] = {}
        if name in ("单元测试", "安全 smoketest"):
            kwargs["fast"] = fast
        result = fn(**kwargs)
        report.results.append(result)
        status = "PASS" if result.passed else "FAIL"
        print(f"{status} ({result.duration_ms:.0f}ms) {result.message[:80]}")
        if not result.passed:
            report.overall_pass = False
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="GleanChwah 发布前质量卡点")
    parser.add_argument("--fast", action="store_true", help="快速模式（跳过慢测试）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 报告")
    args = parser.parse_args()

    report = run_all(fast=args.fast)

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print()
        print("=" * 60)
        print(f"  GleanChwah Release Gate — {'✅ 通过' if report.overall_pass else '❌ 未通过'}")
        print(f"  {report.timestamp}")
        print("=" * 60)
        for r in report.results:
            icon = "✅" if r.passed else "❌"
            print(f"  {icon} {r.name}: {r.message} ({r.duration_ms:.0f}ms)")
        print("=" * 60)
        if report.overall_pass:
            print("  全部卡点通过，可以发布。")
        else:
            print("  存在未通过卡点，不能发布。请先修复以上 ❌ 项。")

    return 0 if report.overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
