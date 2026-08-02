# Docker 部署

## 快速开始

### 开发环境

```bash
docker compose up -d
```

### 生产环境

```bash
# 1. 准备配置
cp .env.production.example .env.production
# 编辑 .env.production，填入密码和 API Key

# 2. 准备 TLS 证书
mkdir -p deploy/certs
# 放入 fullchain.pem 和 privkey.pem

# 3. 启动
docker compose -f docker-compose.prod.yml --env-file .env.production up -d
```

## 生产架构

```
                    ┌─────────────┐
                    │   Nginx     │ :443 (TLS)
                    │  反向代理   │
                    └──────┬──────┘
                           │
                    ┌──────┴──────┐
                    │   API       │ :8765
                    │  FastAPI    │
                    └──┬────┬──┬──┘
                       │    │  │
              ┌────────┴┐ ┌─┴──┴─┐
              │PostgreSQL│ │Redis │
              │  :5432   │ │:6379 │
              └──────────┘ └──────┘
```

## 资源限制

生产环境默认资源限制：

| 服务 | 内存限制 | CPU 限制 |
|------|---------|---------|
| API | 2GB | 2.0 |
| PostgreSQL | 1GB | 1.0 |
| Redis | 512MB | 0.5 |
| Nginx | 256MB | 0.5 |
| Prometheus | 512MB | - |
| Grafana | 512MB | - |

## 日志

所有服务使用 `json-file` 日志驱动，自动轮转：

```yaml
logging:
  driver: json-file
  options:
    max-size: "10m"
    max-file: "3"
```

## 监控

生产环境包含 Prometheus + Grafana：

- Prometheus: 内部端口 9090
- Grafana: `https://your-domain/grafana`

## 多租户模式

```bash
docker compose --profile multi-tenant up -d
```

启用 PostgreSQL + Redis + SSO 认证。

## 健康检查

```bash
# API 健康
curl http://localhost:8765/api/health

# 容器状态
docker compose ps
```