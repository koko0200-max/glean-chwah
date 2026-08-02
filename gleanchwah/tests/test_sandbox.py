"""Tests for gleanchwah.sandbox.executor — SandboxExecutor."""

from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.sandbox.executor import SandboxError, SandboxExecutor


class TestSandboxError:
    def test_is_exception(self):
        assert issubclass(SandboxError, Exception)

    def test_raise(self):
        with pytest.raises(SandboxError):
            raise SandboxError("test")


class TestSandboxExecutor:
    """SandboxExecutor: safe code and shell execution via safe_subprocess."""

    @pytest.fixture
    def executor(self):
        return SandboxExecutor()

    def test_init(self):
        ex = SandboxExecutor()
        assert ex is not None

    @pytest.mark.asyncio
    async def test_exec_python_simple(self, executor):
        """Test exec_python with valid code — mock safe_subprocess.run."""
        mock_result = MagicMock()
        mock_result.stdout = "2\n"
        mock_result.stderr = ""
        mock_result.returncode = 0

        with patch("gleanchwah.sandbox.executor.safe_subprocess.run", return_value=mock_result):
            result = await executor.exec_python("x = 1 + 1\nprint(x)", timeout=10)
        assert isinstance(result, dict)
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_exec_python_print(self, executor):
        mock_result = MagicMock()
        mock_result.stdout = "hello sandbox\n"
        mock_result.stderr = ""
        mock_result.returncode = 0

        with patch("gleanchwah.sandbox.executor.safe_subprocess.run", return_value=mock_result):
            result = await executor.exec_python("print('hello sandbox')", timeout=10)
        assert "hello" in result["stdout"]

    @pytest.mark.asyncio
    async def test_exec_python_error(self, executor):
        mock_result = MagicMock()
        mock_result.stdout = ""
        mock_result.stderr = "ValueError: test error\n"
        mock_result.returncode = 1

        with patch("gleanchwah.sandbox.executor.safe_subprocess.run", return_value=mock_result):
            result = await executor.exec_python("raise ValueError('test error')", timeout=10)
        assert isinstance(result, dict)
        assert result["success"] is False
        assert "ValueError" in result["stderr"]

    @pytest.mark.asyncio
    async def test_exec_python_syntax_error(self, executor):
        mock_result = MagicMock()
        mock_result.stdout = ""
        mock_result.stderr = "SyntaxError: invalid syntax\n"
        mock_result.returncode = 1

        with patch("gleanchwah.sandbox.executor.safe_subprocess.run", return_value=mock_result):
            result = await executor.exec_python("this is not valid python!!!", timeout=10)
        assert isinstance(result, dict)
        assert result["success"] is False
        assert "SyntaxError" in result["stderr"]

    @pytest.mark.asyncio
    async def test_exec_shell_echo(self, executor):
        mock_result = MagicMock()
        mock_result.stdout = "hello\n"
        mock_result.stderr = ""
        mock_result.returncode = 0

        with patch("gleanchwah.security.safe_subprocess.subprocess.run", return_value=mock_result):
            result = await executor.exec_shell("echo hello", timeout=10)
        assert isinstance(result, dict)
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_exec_shell_nonexistent(self, executor):
        mock_result = MagicMock()
        mock_result.stdout = ""
        mock_result.stderr = "command not found\n"
        mock_result.returncode = 127

        with patch("gleanchwah.security.safe_subprocess.subprocess.run", return_value=mock_result):
            result = await executor.exec_shell("nonexistent_command_12345", timeout=10)
        assert isinstance(result, dict)
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_exec_shell_blocked_command(self, executor):
        """Dangerous commands should be blocked before execution."""
        result = await executor.exec_shell("rm -rf /", timeout=10)
        assert result["success"] is False
        assert "blocked" in result["stderr"].lower()

    @pytest.mark.asyncio
    async def test_exec_shell_blocked_case_insensitive(self, executor):
        """Case/spacing tricks (e.g. 'RM  -RF') must not bypass the blocklist."""
        for cmd in ("RM -RF /", "Rm -Rf /", "mkfs.ext4 /dev/sda"):
            result = await executor.exec_shell(cmd, timeout=10)
            assert result["success"] is False
            assert "blocked" in result["stderr"].lower(), cmd


class TestHardenedSandbox:
    """Regression tests for the hardened (AST-aware) sandbox."""

    def test_scan_imports_blocks_submodule(self):
        from gleanchwah.security.hardened_sandbox import HardenedSandbox

        blocked = HardenedSandbox()._scan_imports("import subprocess")
        assert "subprocess" in blocked

    def test_scan_imports_blocks_from_os_import_system(self):
        from gleanchwah.security.hardened_sandbox import HardenedSandbox

        # Previously evadable via `from os import system` (no "os.system" literal).
        blocked = HardenedSandbox()._scan_imports("from os import system")
        assert any("system" in b for b in blocked)

    def test_scan_imports_allows_safe_os_usage(self):
        from gleanchwah.security.hardened_sandbox import HardenedSandbox

        blocked = HardenedSandbox()._scan_imports("import os\nprint(os.getcwd())")
        assert blocked == []

    def test_exec_shell_network_blocked_when_disallowed(self):
        import asyncio

        from gleanchwah.security.hardened_sandbox import HardenedSandbox

        sb = HardenedSandbox()
        result = asyncio.run(sb.exec_shell("curl https://example.com", allow_network=False))
        assert result["success"] is False
        assert "network" in result["stderr"].lower()

    def test_exec_shell_network_allowed_when_enabled(self):
        import asyncio

        from gleanchwah.security.hardened_sandbox import HardenedSandbox

        sb = HardenedSandbox()
        # allow_network=True must not trigger the network block (command still
        # fails only if it is inherently dangerous).
        result = asyncio.run(sb.exec_shell("curl https://example.com", allow_network=True))
        assert "network" not in result["stderr"].lower()
