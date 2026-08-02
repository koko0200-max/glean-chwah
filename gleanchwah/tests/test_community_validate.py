"""测试 gleanchwah.community.validate — 社区注册表校验 CLI。"""

from __future__ import annotations

from gleanchwah.community.validate import DEFAULT_REGISTRY

# ── 常量 ──────────────────────────────────────────────────────────────────


def test_default_registry_path_exists():
    """测试默认注册表路径定义。"""
    assert DEFAULT_REGISTRY is not None
    from pathlib import Path

    assert isinstance(DEFAULT_REGISTRY, Path)


def test_default_registry_has_valid_name():
    """测试默认注册表路径指向 registry.json。"""
    assert DEFAULT_REGISTRY.name == "registry.json"


def test_default_registry_has_community_parent():
    """测试默认注册表路径的父目录是 community。"""
    assert DEFAULT_REGISTRY.parent.name == "community"


# ── main 函数签名 ─────────────────────────────────────────────────────────


def test_main_function_exists():
    """测试 main 函数存在。"""
    from gleanchwah.community.validate import main

    assert callable(main)


def test_main_defaults_no_args():
    """测试 main() 在不传参数时使用默认值。"""
    from gleanchwah.community.validate import main

    result = main([])
    # 结果应该是 0（成功）或 1（失败），取决于文件是否存在
    assert result in (0, 1)


def test_main_returns_exit_code():
    """测试 main 返回整数退出码。"""
    from gleanchwah.community.validate import main

    result = main(["--no-skill-files"])
    assert isinstance(result, int)
    assert result in (0, 1)


# ── argparse 参数 ──────────────────────────────────────────────────────────


def test_main_accepts_registry_arg():
    """测试 main 接受 --registry 参数。"""
    from gleanchwah.community.validate import main

    # 使用不存在的文件路径应返回 1
    result = main(["--registry", "/nonexistent/registry.json"])
    assert result == 1  # 文件不存在，校验失败


def test_main_accepts_no_skill_files_flag():
    """测试 main 接受 --no-skill-files 标志。"""
    from gleanchwah.community.validate import main

    result = main(["--no-skill-files"])
    assert result in (0, 1)
