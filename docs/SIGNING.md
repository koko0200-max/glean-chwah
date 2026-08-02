# 桌面端代码签名与公证（§5.6）

`desktop/electron-builder.yml` 已配置 Windows / macOS 代码签名块。**默认情况下这些块是惰性的**——当对应的环境变量（CI 机密）未设置时，构建产物保持**未签名**，本地开发构建不受任何影响。

## Windows（NSIS 安装包）

| 环境变量 | 说明 |
|---|---|
| `WIN_CODESIGN_CERT_FILE` | PFX 证书路径（如 `build/codesign.pfx`） |
| `WIN_CODESIGN_CERT_PASSWORD` | PFX 密码 |

未设置时 `certificateFile` 为空 → electron-builder 跳过签名，`signDlls` 不生效。

CI 示例：

```bash
export WIN_CODESIGN_CERT_FILE=build/codesign.pfx
export WIN_CODESIGN_CERT_PASSWORD="$CI_WIN_PFX_PASSWORD"
cd desktop && npm run build:electron
```

## macOS（DMG，含公证）

| 环境变量 | 说明 |
|---|---|
| `MAC_CODESIGN_IDENTITY` | "Developer ID Application" 或 Installer 身份（如 `Developer ID Application: xxx (TEAMID)`） |
| `MAC_NOTARIZE_APPLE_ID` | 用于公证的 Apple ID |
| `MAC_NOTARIZE_APPLE_PASSWORD` | App 专用密码 |
| `MAC_NOTARIZE_TEAM_ID` | Apple Developer Team ID |

`hardenedRuntime: true` 与 `gatekeeperAssess: false` 已在配置中常开，但它们**只在存在 `identity` 时于签名阶段生效**，因此未签名开发构建不会受影响。`entitlements` 指向 `desktop/build/entitlements.mac.plist`（主进程）与 `entitlements.mac.inherit.plist`（子进程继承）。

CI 示例：

```bash
export MAC_CODESIGN_IDENTITY="Developer ID Application: 拾遗团队 (TEAMID)"
export MAC_NOTARIZE_APPLE_ID="ci@your-domain.com"
export MAC_NOTARIZE_APPLE_PASSWORD="$CI_MAC_APP_PASSWORD"
export MAC_NOTARIZE_TEAM_ID="TEAMID"
cd desktop && npm run build:electron
```

## 安全约束（务必遵守）

- **私钥/证书与密码只存在于 CI 机密**，绝不写入仓库（见 `.gitignore` 与 `CODEOWNERS`）。
- 未签名构建仅限本地开发；对外分发（Release）必须经过签名 + macOS 公证，否则会触发 SmartScreen / Gatekeeper 拦截。
- `electron-builder.yml` 中签名字段一律走 `${env.*}` 插值，仓库内不出现任何凭据明文。
