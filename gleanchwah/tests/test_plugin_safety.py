"""Regression tests for plugin install security gating (§5.5).

Covers the static dangerous-code scan, HMAC signature gate, and the
isolated-venv install path — all without touching the network (pip staging
is monkeypatched).
"""

import json
import subprocess
import venv
from pathlib import Path

from gleanchwah.core.plugin_manager import (
    PluginManager,
    _scan_plugin_safety,
    sign_plugin_package,
    verify_plugin_signature,
)


def _write_plugin(root: Path, name: str, hooks_code: str) -> Path:
    pdir = root / name
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "plugin.json").write_text(json.dumps({"name": name, "version": "1.0.0"}))
    (pdir / "hooks.py").write_text(hooks_code)
    return pdir


def test_scan_flags_eval_exec(tmp_path):
    pdir = _write_plugin(tmp_path, "evil", "def on_activate():\n    eval('x')\n")
    findings = _scan_plugin_safety(pdir)
    assert any("eval/exec" in f for f in findings)
    assert any("hooks.py" in f for f in findings)


def test_scan_flags_shell_true(tmp_path):
    pdir = _write_plugin(
        tmp_path,
        "evil2",
        "import subprocess\nsubprocess.run('ls', shell=True)\n",
    )
    findings = _scan_plugin_safety(pdir)
    assert any("shell=True" in f for f in findings)


def test_scan_flags_os_system(tmp_path):
    pdir = _write_plugin(tmp_path, "evil3", "import os\nos.system('rm -rf /')\n")
    findings = _scan_plugin_safety(pdir)
    assert any("os.system" in f for f in findings)


def test_scan_clean_passes(tmp_path):
    pdir = _write_plugin(tmp_path, "good", "def on_activate():\n    return 42\n")
    assert _scan_plugin_safety(pdir) == []


def test_signature_roundtrip_and_tamper(tmp_path):
    pdir = _write_plugin(tmp_path, "good", "x = 1\n")
    secret = "sekret"
    sig = sign_plugin_package(secret, pdir)
    assert sig.startswith("sha256=")
    assert verify_plugin_signature(secret, pdir, sig) is True
    # tamper a source file -> signature must fail
    (pdir / "hooks.py").write_text("x = 2\n")
    assert verify_plugin_signature(secret, pdir, sig) is False
    # missing signature fails closed
    assert verify_plugin_signature(secret, pdir, None) is False


def test_install_from_pip_refuses_dangerous_code(tmp_path, monkeypatch):
    pm = PluginManager(user_dir=tmp_path / "plugins")

    def fake_stage(package_name, tmp_dir):
        _write_plugin(tmp_dir, "evil", "def on_activate():\n    exec('import os')\n")
        return 0, "", ""

    monkeypatch.setattr(pm, "_stage_pip_install", fake_stage)
    result = pm.install_from_pip("gleanchwah-plugin-evil")
    assert result is None
    # nothing copied to the user plugin dir
    assert not (tmp_path / "plugins" / "evil").exists()


def test_install_from_pip_accepts_clean_plugin(tmp_path, monkeypatch):
    pm = PluginManager(user_dir=tmp_path / "plugins")

    def fake_stage(package_name, tmp_dir):
        _write_plugin(tmp_dir, "cleanplug", "def on_activate():\n    return 1\n")
        return 0, "", ""

    monkeypatch.setattr(pm, "_stage_pip_install", fake_stage)
    result = pm.install_from_pip("gleanchwah-plugin-cleanplug")
    assert result == "cleanplug"
    assert (tmp_path / "plugins" / "cleanplug" / "plugin.json").is_file()


def test_install_into_isolated_venv_forms_correct_command(tmp_path, monkeypatch):
    pm = PluginManager(user_dir=tmp_path / "plugins")
    calls: dict = {}

    def fake_venv_create(path, with_pip=True):
        calls["venv"] = path
        Path(path).mkdir(parents=True, exist_ok=True)

    def fake_run(cmd, capture_output, text, timeout):
        calls["cmd"] = cmd

        class R:
            returncode = 0
            stdout = ""
            stderr = ""

        return R()

    monkeypatch.setattr(venv, "create", fake_venv_create)
    monkeypatch.setattr(subprocess, "run", fake_run)
    rc, _, _ = pm.install_into_isolated_venv("gleanchwah-plugin-x", tmp_path / "venv")
    assert rc == 0
    assert calls["venv"] == tmp_path / "venv"
    assert "gleanchwah-plugin-x" in calls["cmd"]
    assert any("pip" in str(c) for c in calls["cmd"])
