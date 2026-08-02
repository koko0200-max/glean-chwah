# GleanChwah 完整打包结果 — 2026-07-24

> 执行时间：2026-07-24 13:10-13:28
> 执行人：开源管家 AI

---

## 📦 打包成功方案

### ✅ 方案 A：免安装便携版（推荐）

**文件位置**：
```text
cower/desktop/release/GleanChwah-0.1.0-Portable.zip (110MB)
```

**解压后**：
```text
win-unpacked/
├── GleanChwah.exe        (主程序，双击运行)
├── resources/app.asar  (应用代码)
└── *.dll / *.pak       (Chromium 运行时)
```

**使用方法**：
1. 解压 `GleanChwah-0.1.0-Portable.zip`
2. 双击 `GleanChwah.exe` 启动
3. 无需安装，绿色便携

**系统要求**：
- Windows 10/11（x64）
- 无需预装 Python 或 Node.js

---

### ✅ 方案 B：Python Wheel 包（开发者用）

**构建命令**：
```bash
pip install build
python -m build
```

**输出**：
```text
dist/gleanchwah-0.1.0-py3-none-any.whl (~50KB)
```

**使用方法**：
```bash
pip install gleanchwah-0.1.0-py3-none-any.whl
gleanchwah run
```

---

## 🚀 快速开始

### 普通用户

1. 下载 `GleanChwah-0.1.0-Portable.zip`
2. 解压到任意目录
3. 双击 `GleanChwah.exe`

### 开发者

```bash
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah
pip install -e .
gleanchwah run
```

---

## 📊 打包详情

| 组件 | 大小 | 说明 |
|------|------|------|
| 前端 UI (Vite) | 214KB JS + 20KB CSS | React + TailwindCSS |
| Electron 主程序 | 188MB | 含 Chromium 运行时 |
| 便携版 ZIP | 110MB | 压缩后 |
| Python Wheel | ~50KB | 纯 Python 代码 |

---

## 🛠️ 打包步骤记录

### 1️⃣ 构建前端

```bash
cd gleanchwah/desktop/ui
npm install          # 142 packages
npm run build        # 42.77s
# → ui/dist/ (214KB JS + 20KB CSS)
```

### 2️⃣ 安装 Electron

```bash
cd gleanchwah/desktop
npm install          # 401 packages
# → node_modules/electron (33.4.11)
```

### 3️⃣ 打包

```bash
npm run build:electron
# → release/win-unpacked/GleanChwah.exe (188MB)
```

### 4️⃣ 打包便携版

```powershell
Compress-Archive -Path release/win-unpacked -DestinationPath GleanChwah-0.1.0-Portable.zip
# → 110MB
```

---

## ⚠️ 已知问题

### NSIS 安装包打包失败

**原因**：electron-builder 的 `rcedit-x64.exe` 无法修改 exe 元数据（Windows 符号链接权限问题）

**解决方案**：
1. 使用免安装版（推荐）
2. 以管理员身份运行打包命令
3. 使用 Inno Setup 等第三方打包工具

---

## 📁 目录结构

```text
cower/
├── desktop/
│   ├── release/
│   │   ├── win-unpacked/          # 免安装版（269MB）
│   │   │   ├── GleanChwah.exe       # 主程序
│   │   │   └── ...
│   │   └── GleanChwah-0.1.0-Portable.zip  # 便携版（110MB）✅
│   ├── ui/dist/                   # 前端构建产物
│   ├── electron/main.js           # Electron 主进程
│   └── electron-builder.yml       # 打包配置
├── dist/
│   └── gleanchwah-0.1.0-py3-none-any.whl  # Python 包（可选）
└── PACKAGING.md                   # 打包指南
```

---

## 🎯 分发建议

### 给普通用户
- 分发 `GleanChwah-0.1.0-Portable.zip`（110MB）
- 用户解压后双击 `GleanChwah.exe` 即可使用

### 给开发者
- 分发源码 + `pip install -e .`
- 或分发 `gleanchwah-0.1.0-py3-none-any.whl`

---

## 📝 配置文件

- `desktop/package.json` — npm 脚本和依赖
- `desktop/electron-builder.yml` — electron-builder 配置
- `desktop/electron/main.js` — Electron 主进程
- `desktop/ui/vite.config.ts` — Vite 构建配置

---

**打包完成时间：2026-07-24 13:28**
