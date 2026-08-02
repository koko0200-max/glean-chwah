#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bootstrap_local_model.py — GleanChwah 本地小模型接入探针 (Phase 0).

目的
----
验证 GleanChwah 能否把本地小模型（Ollama / llama.cpp）作为零 token 成本的
推理后端，并通过 ModelFactory.switch_provider("ollama", ...) 接进框架。

这是「混合自托管训练飞轮」的第一步：本地模型负责廉价且高频的路由 / 分类 /
场景模拟 / 自评，云端强模型只做高价值推理，从而大幅节省 API token。

做了什么（默认非破坏性；--pull / --auto-install 才会写盘）
  1. 检测 Ollama 是否已安装并在 :11434 监听。
  2. 若未运行但已安装，尝试后台拉起 ollama serve。
  3. 确保默认模型可用（ollama list；缺失且带 --pull 时 ollama pull）。
  4. 通过 ModelFactory（可用时）或直接 HTTP 向 OpenAI 兼容端点发冒烟请求。
  5. 报告该路径是否零成本（本地推理无需 API key）。

用法
----
  python scripts/bootstrap_local_model.py                  # 检测 + 拉起 + 冒烟（不拉模型）
  python scripts/bootstrap_local_model.py --pull           # 缺模型时自动 ollama pull
  python scripts/bootstrap_local_model.py --model qwen2.5:3b
  python scripts/bootstrap_local_model.py --check          # 仅检测，不做任何改动
  python scripts/bootstrap_local_model.py --auto-install   # 尝试自动安装 Ollama

注意
----
ModelFactory 的 OpenAI 兼容端点拼法为 {base_url}/chat/completions，
因此 Ollama 的 base_url 必须是 http://localhost:11434/v1（仓库默认已更正）。
llama.cpp 的 OpenAI server 同理用 http://127.0.0.1:8399/v1（即内置 "local" provider）。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

OLLAMA_DEFAULT_URL = "http://localhost:11434/v1"
KNOWN_BIN_DIRS = [
    r"C:\Users\{}\AppData\Local\Programs\Ollama\ollama.exe".format(
        os.environ.get("USERNAME", "")
    ),
    r"C:\Program Files\Ollama\ollama.exe",
    "/usr/local/bin/ollama",
    "/opt/homebrew/bin/ollama",
]


def log(msg: str) -> None:
    print(f"[bootstrap] {msg}", flush=True)


def detect_ollama_binary() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    for p in KNOWN_BIN_DIRS:
        if p and os.path.exists(p):
            return p
    return None


def check_health(base_url: str, timeout: float = 3.0) -> bool:
    url = base_url.rstrip("/") + "/models"
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def start_ollama(binary: str) -> bool:
    log("尝试后台拉起 ollama serve ...")
    try:
        subprocess.Popen(
            [binary, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:  # noqa: BLE001
        log(f"启动失败: {e}")
        return False
    for _ in range(10):
        time.sleep(1.5)
        if check_health(OLLAMA_DEFAULT_URL):
            log("ollama 已就绪")
            return True
    log("等待超时，ollama 未响应")
    return False


def ensure_model(binary: str, model: str, pull: bool) -> bool:
    try:
        out = subprocess.run(
            [binary, "list"], capture_output=True, text=True, timeout=30
        )
        if model in out.stdout:
            return True
    except Exception:  # noqa: BLE001
        pass
    if not pull:
        log(f"模型 {model} 未找到；用 --pull 自动拉取，或手动: ollama pull {model}")
        return False
    log(f"ollama pull {model}（首次会下载数 GB，请耐心等待）...")
    try:
        subprocess.run([binary, "pull", model], check=True)
        return True
    except Exception as e:  # noqa: BLE001
        log(f"拉取失败: {e}")
        return False


def smoke_direct(base_url: str, model: str, prompt: str) -> bool:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "temperature": 0.2,
        "max_tokens": 128,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            resp = json.loads(r.read().decode("utf-8"))
        content = resp["choices"][0]["message"]["content"]
        log(f"本地模型回复: {content!r}")
        log("✓ 零 token 成本本地推理路径验证通过（无需 API key）")
        return True
    except urllib.error.HTTPError as e:
        log(f"HTTP 错误 {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}")
    except Exception as e:  # noqa: BLE001
        log(f"冒烟失败: {e}")
    return False


def smoke_via_framework(base_url: str, model: str, prompt: str) -> bool:
    try:
        from gleanchwah.core.models import ModelFactory
    except Exception as e:  # noqa: BLE001
        log(f"框架未可导入（{e}）；改用直接 HTTP 验证")
        return False
    try:
        mf = ModelFactory()
        mf.switch_provider("ollama", base_url=base_url)
        reply = asyncio.run(
            mf.chat("ollama", model, [{"role": "user", "content": prompt}])
        )
        log(f"ModelFactory 经 ollama 回复: {reply!r}")
        log("✓ ModelFactory.ollama 接入验证通过")
        return True
    except Exception as e:  # noqa: BLE001
        log(f"ModelFactory 路径失败: {e}")
        return False


def try_auto_install() -> bool:
    log("尝试自动安装 Ollama ...")
    if os.name == "nt":
        try:
            subprocess.run(
                ["winget", "install", "Ollama.Ollama", "--accept-package-agreements",
                 "--accept-source-agreements"],
                check=True,
            )
            return True
        except Exception as e:  # noqa: BLE001
            log(f"winget 安装失败: {e}")
    elif sys.platform == "darwin":
        try:
            subprocess.run(["brew", "install", "ollama"], check=True)
            return True
        except Exception as e:  # noqa: BLE001
            log(f"brew 安装失败: {e}")
    else:
        log("Linux 请手动执行: curl -fsSL https://ollama.com/install.sh | sh")
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="GleanChwah 本地小模型接入探针")
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--base-url", default=OLLAMA_DEFAULT_URL)
    ap.add_argument("--prompt", default="用一句话介绍你自己。")
    ap.add_argument("--pull", action="store_true", help="缺模型时自动 ollama pull")
    ap.add_argument("--auto-install", action="store_true", help="尝试自动安装 Ollama")
    ap.add_argument("--check", action="store_true", help="仅检测，不做任何改动")
    args = ap.parse_args()

    binary = detect_ollama_binary()
    if not binary:
        log("未检测到 Ollama 二进制。")
        if args.auto_install:
            if try_auto_install():
                binary = detect_ollama_binary()
        if not binary:
            log("安装（任选其一）：")
            log("  Windows: winget install Ollama.Ollama   或访问 https://ollama.com/download")
            log("  macOS:   brew install ollama")
            log("  Linux:   curl -fsSL https://ollama.com/install.sh | sh")
            log("装好后重新运行本脚本即可自动拉起并冒烟。")
            if args.check:
                log("--check 模式结束。")
            return 1

    log(f"找到 Ollama: {binary}")
    if not check_health(args.base_url):
        log("Ollama 未运行，尝试拉起...")
        if not start_ollama(binary):
            log("无法启动 Ollama，请手动运行 `ollama serve` 后重试。")
            return 1
    else:
        log("Ollama 已在运行")

    if not ensure_model(binary, args.model, args.pull):
        return 1

    if args.check:
        log("--check 模式：跳过冒烟。框架接入点已就绪：")
        log(f"  ModelFactory().switch_provider('ollama', base_url='{args.base_url}')")
        return 0

    ok = smoke_via_framework(args.base_url, args.model, args.prompt) or smoke_direct(
        args.base_url, args.model, args.prompt
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
