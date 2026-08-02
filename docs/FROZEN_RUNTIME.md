# 自包含桌面运行时（PyInstaller 冻结）

> 目标：让 GleanChwah 桌面端**不再依赖用户机器上已安装的 Python**，安装即可运行。

桌面端后端是一个 FastAPI 服务（`desktop/server/api.py`）。原先 `electron/main.js`
通过 `python -m desktop.server.api` 启动它，要求用户自己装好 Python 3.12+ 与全部
依赖——这跟"顶级交付"还差一步。本方案用 **PyInstaller** 把 Python 解释器、`gleanchwah`
全部模块与第三方依赖冻结成**单个可执行文件**，经 electron-builder `extraResources`
打进安装包。

---

## 1. 架构

```
┌─────────────────────────────────────────────────────────────┐
│ 拾遗.exe (Electron)                                          │
│  ├─ ui/dist/            React + Vite 前端（已构建）            │
│  └─ resources/                                               │
│       ├─ server/gleanchwah-server(.exe)  ← PyInstaller 冻结   │
│       └─ (Electron 运行时)                                    │
└─────────────────────────────────────────────────────────────┘

启动流程 (desktop/electron/main.js):
  app.whenReady()
    └─ startApiServer()
         ├─ 打包态: spawn(resourcesPath/server/gleanchwah-server)   ← 自包含
         └─ 开发态: spawn(python, ["-m","desktop.server.api"])      ← 回退
```

冻结后的 `gleanchwah-server` 是一个 onefile 可执行文件：
- 内部嵌入了 Python 3.13 解释器 + `gleanchwah` + `desktop` + 全部第三方依赖。
- 启动时解压到临时目录（`_MEIxxxx`），读取 `GLEANCHWAH_API_PORT` 环境变量（兼容旧 `API_PORT`）后启动 uvicorn。
- 业务数据（技能库、审计库、配置）写入用户目录 `~/.gleanchwah`，与可执行文件隔离。

---

## 2. 本地构建

```bash
# 0) 进入项目根目录
cd glean-chwah

# 1) 安装构建依赖（一次性；建议用隔离 venv）
python -m pip install -r desktop/requirements-runtime.txt

# 2) 冻结运行时（产出 desktop/dist_runtime/gleanchwah-server[.exe]）
python tools/build_desktop_runtime.py

# 3) 打包整个桌面（UI + 冻结运行时 + Electron）
cd desktop
npm install
npm run build          # = build:runtime && build:ui && build:electron
```

产物：`desktop/dist_runtime/gleanchwah-server`（Windows 为 `.exe`）。该目录已被
`.gitignore` 忽略（单文件约 300–500MB），**不进版本库**——它是构建产物，由 CI 或
开发者本地生成。

### 选项

| 命令 | 产物 | 冷启动 | 体积 |
|------|------|--------|------|
| `python tools/build_desktop_runtime.py` | onefile | 1–3s 解压 | 单文件 |
| `python tools/build_desktop_runtime.py --onedir` | 文件夹 | 几乎瞬时 | 文件夹（略大） |

`onedir` 不每次解压，冷启动更快，但产物是文件夹。默认 onefile 便于分发。

---

## 3. 关键文件

| 文件 | 作用 |
|------|------|
| `tools/freeze_boot.py` | PyInstaller 入口；`from desktop.server.api import run` 并按 `GLEANCHWAH_API_PORT` 启动 uvicorn |
| `tools/build_desktop_runtime.py` | PyInstaller 构建脚本（`--onefile --collect-all gleanchwah --collect-submodules desktop --collect-data jieba,gleanchwah`，排除 `gleanchwah.tests`） |
| `desktop/requirements-runtime.txt` | 构建期依赖（pyinstaller + 项目 + pandas/numpy） |
| `desktop/electron-builder.yml` | `extraResources` 把 `dist_runtime/gleanchwah-server*` 拷到 `resources/server/` |
| `desktop/electron/main.js` | `findServerExe()` 优先启动冻结 exe，否则回退系统 Python |
| `.github/workflows/desktop-build.yml` | CI 在打包前先 `setup-python` + 装依赖 + 冻结运行时 |

---

## 4. 优雅降级

冻结包**不**包含可选重型依赖（MinerU / chromadb / sentence-transformers / whisper 等）。
这些模块在导入时做了防御：缺失则进入 simulation / 本地回退模式，不影响服务启动。
例如：

```
gleanchwah.document.parser [-]: MinerU not installed; using simulation mode
```

因此冻结运行时功能完整，仅失去"需联网/需大模型"的少数高级能力（后续可由
`/api/install-deps` 在企业内网离线补充，或单独打包含这些依赖的变体）。

---

## 5. 排错

**Q: 启动闪退 / 端口无响应**
- 用 `python tools/build_desktop_runtime.py --onedir` 构建，直接运行
  `desktop/dist_runtime/gleanchwah-server` 看控制台报错（onefile 的 `--noconsole`
  会吞掉窗口，排错时临时去掉 `--noconsole` 或加 `--console`）。
- 确认 `GLEANCHWAH_API_PORT` 未被占用（默认 8765，兼容旧 `API_PORT`）。

**Q: `ModuleNotFoundError` 某些子模块**
- 在 `tools/build_desktop_runtime.py` 的 `HIDDEN_IMPORTS` 中补充对应模块，或在
  `COLLECT_ALL` 增加对应包，重新冻结。

**Q: 技能/UI 找不到**
- 技能路径相对冻结包内的 `gleanchwah/skills/builtin` 解析，已随 `--collect-all gleanchwah`
  一起打包；UI 由 Electron 自行加载 `ui/dist`，无需经 FastAPI 托管。

**Q: 体积过大**
- 确认未误收 `gleanchwah.tests`（`--exclude-module gleanchwah.tests` 已排除）。
- 可选重型依赖未被收集（见第 4 节），否则需单独裁剪。
