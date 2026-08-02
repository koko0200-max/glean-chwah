# 安全最佳实践

## API Key 管理

### 环境变量

```bash
# .env 文件（不提交到 git）
GLEANCHWAH_LLM_API_KEY=sk-your-key

# 或使用 secrets manager
GLEANCHWAH_LLM_API_KEY=op://vault/llm/key
```

### 安全解析

拾遗支持从多种来源解析 API Key：

1. 环境变量直接值
2. `op://` 前缀 — 1Password CLI
3. `file://` 前缀 — 从文件读取
4. `vault://` 前缀 — HashiCorp Vault

## 沙箱

代码执行在隔离子进程中：

- **子进程隔离** — 每次执行独立进程
- **超时限制** — 默认 30s
- **资源限制** — CPU/内存/磁盘
- **网络隔离** — 可选禁用网络

## 技能安全扫描

安装技能时自动扫描危险模式：

```python
# 阻断级模式
- rm -rf
- shutil.rmtree
- eval() / exec()
- subprocess(shell=True)
- os.system()

# 警告级模式
- os.remove / os.unlink
- __import__
```

## JWT 认证

```bash
# 启用认证
GLEANCHWAH_AUTH_ENABLED=true
GLEANCHWAH_JWT_SECRET=your-secret

# SSO 模式
GLEANCHWAH_SSO_MOCK=0  # 生产环境设为 0
```

## 生产部署清单

- [ ] TLS 证书已配置
- [ ] JWT_SECRET 已设置（非默认值）
- [ ] POSTGRES_PASSWORD 已设置（强密码）
- [ ] REDIS_PASSWORD 已设置
- [ ] GRAFANA_PASSWORD 已设置
- [ ] .env.production 不在 git 中
- [ ] 防火墙仅开放 80/443 端口
- [ ] 定期备份数据库