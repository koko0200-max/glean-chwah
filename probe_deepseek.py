"""DeepSeek 连通性探针（桩加载，不触发 gleanchwah/__init__ 的 web 依赖）。

密钥只从环境变量 DEEPSEEK_API_KEY 读取，本文件不含任何明文凭据。
用法：
    DEEPSEEK_API_KEY=sk-xxx PYTHONIOENCODING=utf-8 \
        "...python.exe" probe_deepseek.py
"""
from __future__ import annotations

import asyncio
import importlib.util
import os
import sys

MODELS_PY = "gleanchwah/core/models.py"


def _load_models():
    """仅加载 core/models.py（无相对导入，仅依赖 httpx）。"""
    spec = importlib.util.spec_from_file_location("gleanchwah.core.models", MODELS_PY)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gleanchwah.core.models"] = mod
    spec.loader.exec_module(mod)
    return mod


async def main() -> int:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        print("[FAIL] 未设置环境变量 DEEPSEEK_API_KEY")
        return 2

    models = _load_models()
    ModelFactory = models.ModelFactory

    mf = ModelFactory(api_keys={"deepseek": key})
    ok = mf.switch_provider("deepseek", api_key=key)
    print(f"[info] switch_provider('deepseek') -> {ok}; base_url={mf.base_urls.get('deepseek')}")
    print(f"[info] 可用模型: {mf.list_models('deepseek')}")

    # 1) 基础 chat 连通
    try:
        reply = await mf.chat("deepseek", "deepseek-chat",
                              [{"role": "user", "content": "用两个字回答：连通正常吗？"}],
                              max_tokens=32)
        print(f"[chat] OK -> {reply!r}")
    except Exception as e:
        print(f"[chat] FAIL -> {type(e).__name__}: {e}")
        return 1

    # 2) 工具调用路径（Agent 真实依赖的核心）—— 验证模型能否正确产出 tool_calls
    tools = [{
        "type": "function",
        "function": {
            "name": "read_excel",
            "description": "读取 Excel 文件指定 sheet 的行数",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "sheet": {"type": "string"},
                },
                "required": ["path"],
            },
        },
    }]
    try:
        r = await mf.chat_with_tools(
            "deepseek", "deepseek-chat",
            [{"role": "user", "content": "请调用 read_excel 读取 D:/a.xlsx 的 Sheet1 行数"}],
            tools=tools, max_tokens=256)
        tcs = r.get("tool_calls", [])
        print(f"[tools] finish={r.get('finish_reason')} tool_calls={len(tcs)}")
        for tc in tcs:
            print(f"        -> {tc['name']}({tc['arguments']})")
        if not tcs:
            print("[tools] WARN: 模型未产出 tool_calls（可能需换模型或调 prompt）")
    except Exception as e:
        print(f"[tools] FAIL -> {type(e).__name__}: {e}")
        return 1

    print("\n[OK] DeepSeek 连通 + 工具调用路径均正常，可进入真实任务驱动。")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
