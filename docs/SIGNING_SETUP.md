# 桌面安装包代码签名接入指南 (§5.6)

> 配套配置：`desktop/electron-builder.yml` · `.github/workflows/desktop-build.yml`
> 关联文档：[FROZEN_RUNTIME.md](./FROZEN_RUNTIME.md)（Python 运行时冻结）· [PACKAGING.md](https://gitee.com/koko0200/glean-chwah/blob/master/desktop/PACKAGING.md)

## 1. 为什么需要签名

顶级桌面交付的可信链分两层：

| 平台 | 不签名后果 | 签名后 |
|------|-----------|--------|
| **Windows** | SmartScreen 拦截「未知发布者」，双击即红字警告 | 发布者身份可信，SmartScreen 逐步建立信誉 |
| **macOS** | Gatekeeper 直接拦截，需用户手动「仍要打开」 | 正常启动；**经 notarization 后**连手动绕过都不需要 |
| **Linux** | 无签名概念（AppImage/deb 不校验） | 无需处理 |

签名密钥接入设计为 **env-gated（环境变量门控）**：仓库未配置任何 Secrets 时，CI/本地均产出**未签名包**（功能完整，仅缺信任链）；配置 Secrets 后自动升级为可信签名产物。**无需改代码即可切换。**

---

## 2. Windows 代码签名

### 2.1 需要的证书
- 标准代码签名证书（Code Signing Certificate），格式 **PFX**（含私钥）。
- 商业 CA：Sectigo / DigiCert / GlobalSign / Certum（OV 或 EV；EV 自带 SmartScreen 即时信誉，但需硬件令牌）。
- 自签（仅本地测试，用户侧仍警告）：用 `New-SelfSignedCertificate` 或 `openssl` 生成。

### 2.2 仓库 Secrets（2 个）
| Secret 名 | 内容 | 编码 |
|-----------|------|------|
| `WIN_CODESIGN_CERT_FILE` | PFX 证书的 **base64** | `base64 -i cert.pfx` (mac/linux) 或 `[Convert]::ToBase64String([IO.File]::ReadAllBytes("cert.pfx"))` (PowerShell) |
| `WIN_CODESIGN_CERT_PASSWORD` | PFX 导出密码（明文） | 直接粘贴 |

> CI 中 `desktop-build.yml` 会把此 base64 解码成 `$RUNNER_TEMP/codeSign.pfx` 并注入 `WIN_CERT_PATH`；然后在有 secret 时向 `electron-builder.yml` 的 win 段**注入 `signtoolOptions` 块**（含 `certificateFile`/`certificatePassword`/`signDlls`）。`electron-builder.yml` 默认不含任何签名字段——因此未配置 secret 时 Windows 构建自动跳过签名而不报错。

### 2.3 本地测试签名（不依赖 CI）
`electron-builder.yml` 默认只留 `# WIN_SIGN_PLACEHOLDER`，需先把它换成 `signtoolOptions` 再构建：
```bash
cd desktop
export WIN_CERT_PATH="/abs/path/to/test.pfx"
export WIN_CODESIGN_CERT_PASSWORD="test123"
# 临时启用 win 签名（与 CI 注入逻辑一致）
node -e 'const fs=require("fs");let s=fs.readFileSync("electron-builder.yml","utf8");const ph="  # WIN_SIGN_PLACEHOLDER";const nl="  signtoolOptions:\n    certificateFile: \"${env:WIN_CERT_PATH}\"\n    certificatePassword: \"${env:WIN_CODESIGN_CERT_PASSWORD}\"\n    signDlls: true";if(s.includes(ph)){s=s.replace(ph,nl);fs.writeFileSync("electron-builder.yml",s);console.log("win signing enabled");}'
npm run build:electron
```
> 改完记得还原占位符（或 `git checkout electron-builder.yml`），避免把测试证书路径提交进仓库。

---

## 3. macOS 签名 + 公证 (Notarization)

### 3.1 需要的资产
- **Apple Developer Program** 账号（$99/年）。
- **"Developer ID Application"** 证书（用于签名）。
- **"Apple ID" + 专用密码 (App-Specific Password)** + **Team ID**（用于 notarization 提交苹果公证）。

### 3.2 仓库 Secrets（4 个）
| Secret 名 | 内容 | 编码 |
|-----------|------|------|
| `MAC_CERT_P12_BASE64` | Developer ID Application 证书导出的 **p12** 的 base64 | `base64 -i cert.p12` |
| `MAC_CERT_PASSWORD` | p12 导出密码 | 明文 |
| `MAC_CODESIGN_IDENTITY` | 签名身份字符串，如 `Developer ID Application: GleanChwah Team (TEAMIDXXXX)` | 明文 |
| `MAC_NOTARIZE_APPLE_ID` | 你的 Apple ID（邮箱） | 明文 |
| `MAC_NOTARIZE_APPLE_PASSWORD` | Apple ID **专用密码**（非登录密码） | 明文 |
| `MAC_NOTARIZE_TEAM_ID` | 10 位 Team ID | 明文 |

> CI 把上述 `MAC_NOTARIZE_*` secret **自动映射**为 `@electron/notarize` 要求的 `APPLE_ID` / `APPLE_ID_PASSWORD` / `APPLE_TEAM_ID` 环境变量；并用 `apple-actions/import-codesign-certs@v3` 把 p12 导入临时 keychain、`electron-builder` 读取 `MAC_CODESIGN_IDENTITY` 签名。仅在 `MAC_NOTARIZE_APPLE_ID` 存在时，CI 向 `electron-builder.yml` 注入 `mac.notarize` 配置——**因此未配置该 secret 时 mac 构建自动跳过 notarize 而不报错**。`desktop/build/entitlements.mac.plist`（及 `.inherit.plist`）已就位，含 `allow-jit` / `disable-library-validation` / `network.client` 等 Electron 必需权利。

### 3.3 本地测试签名
```bash
export MAC_CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"
# notarization 仅 CI 需要；本地可只签名不出公证
cd desktop && npm run build:electron -- --mac
```

---

## 4. Linux
AppImage / deb **不需要也不支持**代码签名，CI 的 linux 矩阵直接出包，忽略全部签名 Secret。

---

## 5. CI 行为速查（`.github/workflows/desktop-build.yml`）

| 平台 | 配置 Secrets 前 | 配置 Secrets 后 |
|------|----------------|----------------|
| windows-latest | 跳过解码+注入，出**未签名** NSIS | 解码 PFX → 注入 signtoolOptions → 签名 NSIS 安装包 + DLL |
| macos-latest | 跳过导入+注入，出**未签名** DMG | 导入证书 → 注入 notarize 配置 → 签名 → **notarize** |
| ubuntu-latest | 出 AppImage/deb（无签名） | 同左 |

- 每次 push `master` 且改动 `desktop/**` 触发三平台矩阵。
- `--publish never`：CI **只上传 artifact**，不自动建 GitHub Release（发布由专门流程/手动触发，避免每次 push 都发版）。
- 无 secret 时整条签名链路自动跳过，**绝不报错中断构建**。

---

## 6. 端到端验证清单

- [ ] 未配置任何 Secret → CI 三平台全绿，产物可正常安装运行（仅信任警告）
- [ ] Windows：配置 2 个 Secret → 安装包属性显示「数字签名」且发布者正确
- [ ] macOS：配置 4+ 个 Secret → DMG 双击直接打开（无 Gatekeeper 拦截）；`spctl -a -vv /Applications/拾遗.app` 返回 `accepted`
- [ ] 本地：`export WIN_CERT_PATH=...` 后 `npm run build:electron` 产出签名包

## 7. 故障排查
- **Windows「证书找不到」**：确认 `WIN_CODESIGN_CERT_FILE` 是 base64 文本而非路径；CI 解码后应有 `codeSign.pfx`。
- **macOS「identity not found」**：`security find-identity -v` 确认 keychain 已导入；`MAC_CODESIGN_IDENTITY` 字符串需与 `security` 列出的完全一致（含括号 Team ID）。
- **notarization 失败**：专用密码需是 Apple ID 站点的 *app-specific* 密码；Team ID 为 10 位大写。
- **entitlements 缺失**：签名时报 `build/entitlements.mac.plist not found` → 该文件已随仓库提供，勿删除。
