# -*- coding: utf-8 -*-
"""probe_agnes.py — AGNESAPI 连通探针（密钥仅从环境变量读取，绝不硬编码/落盘）

桩模式加载 gleanchwah.core.models.ModelFactory（纯 httpx 依赖，绕过 web 栈），
发一个最小 chat 请求，验证 AGNESAPI 是否 OpenAI 兼容、可达、可用。

用法（密钥走环境变量，不写进任何文件）：
    AGNES_API_KEY=sk-xxx AGNES_BASE_URL=https://<host>/v1 AGNES_MODEL=<model> \
        "C:/Users/ZCGD/.workbuddy/binaries/python/versions/3.13.12/python.exe" probe_agnes.py
"""
from __future__ import annotations

import asyncio
import importlib.util
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PKG = ROOT / "gleanchwah"


def _pkg(name: str, sub: str) -> types.ModuleType:
    m = types.ModuleType(name)
    m.__path__ = [str(PKG / sub)]
    m.__package__ = name
    sys.modules[name] = m
    return m


_g = _pkg("gleanchwah", "")
_g.core = _pkg("gleanchwah.core", "core")


def _load(rel: str, mod: str):
    spec = importlib.util.spec_from_file_location(mod, PKG / rel)
    m = importlib.util.module_from_spec(spec)
    sys.modules[mod] = m
    spec.loader.exec_module(m)
    return m


models = _load("core/models.py", "gleanchwah.core.models")
ModelFactory = models.ModelFactory


async def main() -> None:
    key = os.environ.get("AGNES_API_KEY", "")
    base = os.environ.get("AGNES_BASE_URL", "")
    model = os.environ.get("AGNES_MODEL", "")
    if not (key and base and model):
        print("[probe] 缺少环境变量，退出。需要：AGNES_API_KEY / AGNES_BASE_URL / AGNES_MODEL")
        sys.exit(2)

    mf = ModelFactory()
    mf.switch_provider("agnes", api_key=key, base_url=base)
    print(f"[probe] 目标 endpoint: {base}")
    print(f"[probe] model: {model}")
    try:
        reply = await mf.chat(
            "agnes",
            model,
            [{"role": "user", "content": "用一句话回复：AGNES 连通正常"}],
            max_tokens=50,
        )
        print("[probe] 连通成功 ✅")
        print("回复:", reply)
    except Exception as e:  # noqa: BLE001 — 探针需暴露所有失败原因
        print(f"[probe] 连通失败 ❌ {type(e).__name__}: {e}")


if __name__ == "__main__":
    asyncio.run(main())
