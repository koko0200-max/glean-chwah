#!/usr/bin/env python3
"""配置国内免费大模型 — 智谱AI (GLM)。

智谱AI 提供 2000 万 Token 永久免费额度，适合初次体验。
申请: https://open.bigmodel.cn/ → 注册 → 创建 API Key

用法:
    python scripts/setup_free_llm.py                    # 交互式输入 API Key
    python scripts/setup_free_llm.py --key xxx          # 直接指定
    python scripts/setup_free_llm.py --provider qwen    # 选择其他免费 Provider
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

FREE_PROVIDERS = {
    "glm": {
        "name": "智谱AI (GLM)",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "signup_url": "https://open.bigmodel.cn/",
        "free_quota": "2000 万 Token 永久免费",
    },
    "qwen": {
        "name": "通义千问 (阿里云)",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-turbo",
        "signup_url": "https://dashscope.console.aliyun.com/",
        "free_quota": "新用户 100 万 Token 免费",
    },
    "kimi": {
        "name": "Kimi (月之暗面)",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "signup_url": "https://platform.moonshot.cn/",
        "free_quota": "新用户 15 元免费额度",
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(description="配置国内免费大模型")
    parser.add_argument(
        "--provider",
        default="glm",
        choices=list(FREE_PROVIDERS.keys()),
        help="选择 Provider (默认: glm 智谱AI)",
    )
    parser.add_argument("--key", default="", help="API Key（不指定则交互输入）")
    args = parser.parse_args()

    provider = FREE_PROVIDERS[args.provider]
    api_key = args.key

    if not api_key:
        print(f"\n  {provider['name']}")
        print(f"  免费额度: {provider['free_quota']}")
        print(f"  申请地址: {provider['signup_url']}\n")
        api_key = input("  请输入 API Key: ").strip()
        if not api_key:
            print("  ✗ API Key 不能为空")
            return 1

    # 更新 .env
    env_file = Path.cwd() / ".env"
    env_example = Path.cwd() / ".env.example"

    if env_file.exists():
        content = env_file.read_text(encoding="utf-8")
    elif env_example.exists():
        content = env_example.read_text(encoding="utf-8")
    else:
        content = ""

    lines = content.splitlines()
    updated = {
        "GLEANCHWAH_LLM_PROVIDER": args.provider,
        "GLEANCHWAH_LLM_BASE_URL": provider["base_url"],
        "GLEANCHWAH_LLM_API_KEY": api_key,
        "GLEANCHWAH_LLM_MODEL": provider["model"],
    }

    new_lines = []
    found_keys = set()
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0]
            if key in updated:
                new_lines.append(f"{key}={updated[key]}")
                found_keys.add(key)
                continue
        new_lines.append(line)

    # 添加缺失的 key
    for key, val in updated.items():
        if key not in found_keys:
            new_lines.append(f"{key}={val}")

    env_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    print(f"\n  ✓ 已配置 {provider['name']}")
    print(f"    Provider:  {args.provider}")
    print(f"    Model:     {provider['model']}")
    print(f"    Base URL:  {provider['base_url']}")
    print(f"    .env:      {env_file}")
    print("\n  现在可以运行: gleanchwah run\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())