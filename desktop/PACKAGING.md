---
title: GleanChwah Desktop Packaging Guide
version: v0.7.0
date: 2026-07-24
status: stable
scope: desktop/packaging
---

# GleanChwah 桌面应用打包指南

## 📦 打包方案

### ✅ 方案 A：免安装版（推荐，已成功）

**位置**：
```text
desktop/release/win-unpacked/
├── GleanChwah.exe        (188MB，主程序)
├── resources/          (应用资源)
└── *.dll / *.pak       (Chromium 运行时)
```

**使用**：
- 直接双击 `GleanChwah.exe` 运行，无需安装
- 可以整个目录打包成 zip 分发

**优势**：
- 打包快速（已完成）
- 无需管理员权限
- 绿色便携

---

### 方案 B：Python Wheel 包（开发者用）

```bash
# 构建
pip install build
python -m build

# 输出
dist/gleanchwah-0.1.0-py3-none-any.whl

# 分发
pip install gleanchwah-0.1.0-py3-none-any.whl
gleanchwah run
```

---

### 方案 C：NSIS 安装包（可选，需修复）

**失败原因**：
electron-builder 的 `rcedit-x64.exe` 无法修改 exe 元数据（Windows 符号链接权限问题）。

**解决方案**：

#### 方法 1：以管理员身份运行

```powershell
# 以管理员身份打开 PowerShell
cd gleanchwah/desktop
npm run build:electron
```

#### 方法 2：手动打包免安装版

```bash
# 1. 已生成的免安装版可用
cd desktop/release/win-unpacked
./GleanChwah.exe  # 直接运行

# 2. 打包成 zip 分发
Compress-Archive -Path release/win-unpacked -DestinationPath GleanChwah-0.1.0-Portable.zip
```

#### 方法 3：使用其他打包工具

- **Inno Setup**：Windows 经典打包工具
- **7-Zip SFX**：自解压安装包
- **便携版**：直接分发 `win-unpacked` 目录

---

## 🚀 完整打包流程

### 步骤 1：构建前端

```bash
cd gleanchwah/desktop/ui
npm install
npm run build
# → ui/dist/ (214KB JS + 20KB CSS)
```

### 步骤 2：安装 Electron 依赖

```bash
cd gleanchwah/desktop
npm install
# → node_modules/electron
```

### 步骤 3：打包

```bash
npm run build:electron
# → release/win-unpacked/GleanChwah.exe (免安装版)
# → release/GleanChwah-0.1.0-Setup-x64.exe (NSIS 安装包，需修复)
```

---

## 📊 打包结果

| 方案 | 大小 | 状态 | 说明 |
|------|------|------|------|
| 免安装版 | 269MB | ✅ 成功 | 直接运行，绿色便携 |
| NSIS 安装包 | ~180MB | ⚠️ 失败 | rcedit 权限问题 |
| Python Wheel | ~50KB | ✅ 可用 | 开发者用 |

---

## 💡 推荐方案

**给普通用户**：分发免安装版（整个 `win-unpacked` 目录打包成 zip）

**给开发者**：Python Wheel 包（`pip install -e .`）

---

## 📝 打包配置文件

- `desktop/package.json` — npm 脚本和依赖
- `desktop/electron-builder.yml` — electron-builder 配置
- `desktop/electron/main.js` — Electron 主进程

---

**更新时间：2026-07-24 13:25**

---

## 🧊 方案 D：自包含 Python 运行时（PyInstaller，推荐生产）

桌面端后端是 FastAPI 服务（`desktop/server/api.py`），原本依赖用户机器上**已安装
Python + 全部依赖** 才能启动。本方案用 PyInstaller 把 Python 解释器、`gleanchwah`
全部模块与第三方依赖冻结成**单个可执行文件**，经 electron-builder `extraResources`
打进安装包。最终用户**无需安装任何 Python** 即可运行。

### 构建命令

```bash
# 1) 准备构建环境（一次性）
python -m pip install -r desktop/requirements-runtime.txt

# 2) 冻结运行时（产出 desktop/dist_runtime/gleanchwah-server[.exe]）
python tools/build_desktop_runtime.py

# 3) 打包桌面（含 UI + 冻结运行时）
npm run build          # = build:runtime && build:ui && build:electron
```

### 原理

- `tools/freeze_boot.py` 是 PyInstaller 入口，仅 `from desktop.server.api import run`
  并读取 `GLEANCHWAH_API_PORT`（兼容旧 `API_PORT`）启动 uvicorn。
- `tools/build_desktop_runtime.py` 用 `--onefile --collect-all gleanchwah
  --collect-submodules desktop --collect-data jieba,gleanchwah` 收集全部代码与数据
  （技能脚本、jieba 词典等），并排除 `gleanchwah.tests`。
- `desktop/electron/main.js` 在打包态优先启动 `resourcesPath/server/gleanchwah-server[.exe]`；
  开发态回退到 `python -m desktop.server.api`（系统 Python）。
- 可选重型依赖（MinerU / chromadb / sentence-transformers 等）在冻结包中**优雅降级**，
  缺失不影响启动（见 `gleanchwah.document.parser` 的 simulation 模式）。

### 产物与体积

| 产物 | 平台 | 说明 |
|------|------|------|
| `gleanchwah-server.exe` | Windows | ~300–500MB 单文件 |
| `gleanchwah-server` | macOS / Linux | 同上，无扩展名 |

> 首次启动会有 1–3s 解压到临时目录（onefile 特性）。如需更快冷启动可改用
> `python tools/build_desktop_runtime.py --onedir` 生成文件夹版。

详细排错见 [docs/FROZEN_RUNTIME.md](./FROZEN_RUNTIME.md)。
