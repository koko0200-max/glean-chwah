# -*- coding: utf-8 -*-
"""Sandbox ASTGate 增强测试：能力白名单 + 死循环检测 + 产物上限。"""
import io, sys, importlib.util, tempfile, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

sbx = _load("sbxsession", "gleanchwah/sandbox/session.py")
ASTGate = sbx.ASTGate
StatefulSandbox = sbx.StatefulSandbox

passed, failed = [], []
def check(name, cond):
    (passed if cond else failed).append(name)
    print(("[OK]  " if cond else "[FAIL] ") + name)

# ── 1. 正向能力白名单：未授权模块被拒 ──
gate_wl = ASTGate(allow_modules={"pandas", "os"}, enforce_allowlist=True)
v1 = gate_wl.check("import numpy")
check("白名单：未授权模块被拒", not v1.allowed and any("未授权" in r for r in v1.reasons))
v2 = gate_wl.check("import pandas as pd")
check("白名单：授权模块放行", v2.allowed)

# ── 2. 死循环检测：while True 无 break 告警 ──
gate = ASTGate()
v3 = gate.check("while True:\n    x = 1\n")
check("死循环检测：while True 无 break 告警", any("死循环" in w for w in v3.warnings))
v4 = gate.check("while True:\n    break\n")
check("死循环检测：含 break 不误报", not any("死循环" in w for w in v4.warnings))
v5 = gate.check("while x > 0:\n    x -= 1\n")
check("死循环检测：非常量条件不误报", not any("死循环" in w for w in v5.warnings))

# ── 3. 已有拒绝规则仍有效（回归） ──
v6 = gate.check("import os\nos.system('rm -rf /')")
check("回归：os.system 仍被拒", not v6.allowed and any("system" in r for r in v6.reasons))

# ── 4. 产物数量上限 ──
tmp = tempfile.mkdtemp()
try:
    sb = StatefulSandbox(workdir=tmp, gate=ASTGate(), max_artifacts=3)
    for i in range(10):
        with open(os.path.join(tmp, f"f{i}.txt"), "w", encoding="utf-8") as fh:
            fh.write("x")
    arts = sb._scan_artifacts()
    check("产物数量上限生效(<=3)", len(arts) <= 3)
finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

print()
print(f"通过 {len(passed)} / {len(passed)+len(failed)}")
if failed:
    print("失败项:", failed)
sys.exit(1 if failed else 0)
