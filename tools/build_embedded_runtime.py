"""Build a self-contained Python runtime for the desktop app by copying from the
local Python installation. This is faster and more reliable than PyInstaller
for the desktop use-case.

Output: desktop/dist_runtime/python-embed/  (portable Python + site-packages)
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = REPO_ROOT / "desktop" / "dist_runtime" / "python-embed"
PY_VERSION = "3.12"
PY_VER_SHORT = "312"

# Find local Python installation
PY_HOME = Path(sys.executable).parent


def _copy_python_runtime():
    """Copy the core Python runtime files."""
    print(f"[1/4] Copying Python runtime from {PY_HOME} ...")
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    # Core executables
    for name in ["python.exe", "pythonw.exe"]:
        src = PY_HOME / name
        if src.exists():
            shutil.copy2(src, DIST_DIR / name)
            print(f"  + {name}")

    # Core DLL
    dll_name = f"python{PY_VER_SHORT}.dll"
    src_dll = PY_HOME / dll_name
    if src_dll.exists():
        shutil.copy2(src_dll, DIST_DIR / dll_name)
        print(f"  + {dll_name}")

    # python3.dll — small forwarder that PyO3 extension modules (cryptography,
    # pydantic-core, numpy …) link against on Windows. Without it, .pyd files
    # fail with "DLL load failed while importing _rust" because the embedded
    # layout only ships python312.dll.
    py3_dll = PY_HOME / "python3.dll"
    if py3_dll.exists():
        shutil.copy2(py3_dll, DIST_DIR / py3_dll.name)
        print(f"  + python3.dll (PyO3 forwarder)")

    # DLLs directory (extension modules like _sqlite3.pyd, etc.)
    dlls_src = PY_HOME / "DLLs"
    dlls_dst = DIST_DIR / "DLLs"
    if dlls_src.exists():
        if dlls_dst.exists():
            shutil.rmtree(dlls_dst)
        shutil.copytree(dlls_src, dlls_dst)
        count = sum(1 for _ in dlls_dst.rglob("*") if _.is_file())
        print(f"  + DLLs/ ({count} files)")

    # Standard library - copy all but skip heavy/unneeded dirs
    lib_src = PY_HOME / "Lib"
    lib_dst = DIST_DIR / "Lib"
    if lib_dst.exists():
        shutil.rmtree(lib_dst)
    lib_dst.mkdir(parents=True, exist_ok=True)

    skip_patterns = shutil.ignore_patterns(
        "__pycache__", "*.pyc", "*.pyo",
        "test", "tests", "idlelib", "tkinter",
        "turtledemo", "ensurepip", "pydoc_data",
        "site-packages",  # installed separately via pip
    )

    shutil.copytree(lib_src, lib_dst, ignore=skip_patterns, dirs_exist_ok=True)
    count = sum(1 for _ in lib_dst.rglob("*") if _.is_file())
    print(f"  + Lib/ ({count} files)")


def _install_dependencies():
    """Install project dependencies into the embedded Python's site-packages."""
    print("[2/4] Installing project dependencies ...")
    embed_python = DIST_DIR / "python.exe"

    # Copy project requirements
    req_file = REPO_ROOT / "requirements.txt"
    if not req_file.exists():
        print("  ! No requirements.txt found, skipping")
        return

    # Install pip first into the embedded env
    env = os.environ.copy()
    env["PYTHONPATH"] = ""

    # Use the embedded python to install
    cmd = [
        str(embed_python), "-m", "pip", "install",
        "--no-warn-script-location",
        "-r", str(req_file),
    ]
    print(f"  Running: {' '.join(cmd[:5])} ...")
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ! pip install failed (exit {result.returncode})")
        print(f"  stderr: {result.stderr[-500:]}")
    else:
        print("  + Dependencies installed")


def _copy_project_code():
    """Copy the gleanchwah and desktop packages into the embedded env."""
    print("[3/4] Copying project code ...")
    site_packages = DIST_DIR / "Lib" / "site-packages"

    # Copy gleanchwah package
    src_pkg = REPO_ROOT / "gleanchwah"
    dst_pkg = site_packages / "gleanchwah"
    if src_pkg.exists():
        if dst_pkg.exists():
            shutil.rmtree(dst_pkg)
        shutil.copytree(
            src_pkg, dst_pkg,
            ignore=shutil.ignore_patterns(
                "tests", "__pycache__", "*.pyc", "*.pyo",
                "*.egg-info", "*.dist-info",
            ),
        )
    # Strip editable-install leftovers (host-site .pth pointing at repo path)
    for pth in dst_pkg.parent.glob("__editable__*.pth"):
        pth.unlink()
        print(f"  - removed host editable marker: {pth.name}")
    count = sum(1 for _ in dst_pkg.rglob("*") if _.is_file())
    print(f"  + gleanchwah/ ({count} files)")

    # Copy desktop/server package
    src_desktop = REPO_ROOT / "desktop" / "server"
    dst_desktop = site_packages / "desktop" / "server"
    if src_desktop.exists():
        if dst_desktop.exists():
            shutil.rmtree(dst_desktop)
        dst_desktop.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            src_desktop, dst_desktop,
            ignore=shutil.ignore_patterns(
                "__pycache__", "*.pyc", "*.pyo",
            ),
        )
        # Add __init__.py for desktop package
        (dst_desktop.parent / "__init__.py").write_text("")
        count = sum(1 for _ in dst_desktop.rglob("*") if _.is_file())
        print(f"  + desktop/server/ ({count} files)")

    # Copy tools/freeze_boot.py as entry point
    boot_src = REPO_ROOT / "tools" / "freeze_boot.py"
    if boot_src.exists():
        shutil.copy2(boot_src, DIST_DIR / "gleanchwah_server.py")
        print("  + gleanchwah_server.py (entry point)")

    # Copy built frontend UI into gleanchwah/ui_dist
    ui_src = REPO_ROOT / "desktop" / "ui" / "dist"
    ui_dst = site_packages / "gleanchwah" / "ui_dist"
    if ui_src.exists():
        if ui_dst.exists():
            shutil.rmtree(ui_dst)
        shutil.copytree(ui_src, ui_dst)
        count = sum(1 for _ in ui_dst.rglob("*") if _.is_file())
        print(f"  + ui_dist/ ({count} files, from desktop/ui/dist)")
    else:
        print("  ! desktop/ui/dist not found — skip ui_dist copy")


def _create_startup_script():
    """Create a startup batch script for convenience."""
    print("[4/4] Creating startup script ...")
    bat_content = """@echo off
REM GleanChwah Desktop API Server - Self-contained launcher
cd /d "%~dp0"
set PYTHONPATH=
set GLEANCHWAH_API_HOST=127.0.0.1
set GLEANCHWAH_API_PORT=8765
python.exe gleanchwah_server.py
"""
    (DIST_DIR / "start_server.bat").write_text(bat_content)
    print("  + start_server.bat")


def _print_summary():
    """Print build summary."""
    total_size = sum(f.stat().st_size for f in DIST_DIR.rglob("*") if f.is_file())
    total_files = sum(1 for _ in DIST_DIR.rglob("*") if _.is_file())
    size_mb = total_size / (1024 * 1024)
    print()
    print("=" * 60)
    print("Build Summary")
    print(f"  Output:      {DIST_DIR}")
    print(f"  Total files: {total_files}")
    print(f"  Total size:  {size_mb:.1f} MB")
    print(f"  Entry point: gleanchwah_server.py")
    print(f"  Launch:      python.exe gleanchwah_server.py")
    print("=" * 60)


if __name__ == "__main__":
    print("=" * 60)
    print("Building GleanChwah Embedded Python Runtime")
    print("=" * 60)
    _copy_python_runtime()
    _copy_project_code()
    _create_startup_script()
    _print_summary()
    print()
    print("NOTE: Dependencies need to be installed separately via:")
    print(f"  {DIST_DIR / 'python.exe'} -m pip install -r requirements.txt")