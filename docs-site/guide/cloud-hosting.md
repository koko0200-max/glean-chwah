# P3-1 云端托管版蓝图（GleanChwah Cloud）

> 对应评测报告 P3-1「云端托管版」。本文档为产品级架构设计草案，非代码实现；用于指导后续版本规划。

## 一、目标

推出 **GleanChwah Cloud（SaaS）**，进一步降低使用门槛：用户无需本地安装 Python/Electron，开箱即用 Agent + BI + RAG + 学习进化全家桶。

## 二、架构分层

| 层 | 职责 | 复用现状 |
|----|------|----------|
| 接入层 | Web UI（响应式）、OpenAPI、SSO（已有 `enterprise/sso_routes.py`） | ✅ 复用 |
| 多租户 | 数据隔离（已有 `multi_tenant/isolation.py`）、配额（已有 `enterprise/billing_routes.py`） | ✅ 复用 |
| 运行时 | 统一 API 入口（已有 `gleanchwah/api.py`，P1-4）、`Dockerfile.api`（P1-3） | ✅ 复用 |
| 可观测 | LangFuse/Phoenix 适配（已有 `langfuse_adapter.py`，P2-1） | ✅ 复用 |
| 编排 | Kubernetes / 托管容器，按租户弹性伸缩 | 🟡 新增 |

## 三、部署形态

1. **单租户镜像**：`Dockerfile.api` 已具备，可直接部署到任意云
2. **多租户 SaaS**：在单租户镜像之上叠加隔离层 + 计费层
3. **边缘/私有化**：提供 Helm Chart 或 docker-compose 模板（后续）

## 四、计费模型（建议）

- Free：个人试用，限技能数 / 月调用
- Pro：团队，含 BI 分析 + RAG 容量
- Enterprise：私有化 / 自定义模型接入

## 五、里程碑

- v1.0.0：单租户镜像正式发布（依赖 P1-3/P1-4 已完成）
- v1.1.0：多租户隔离 + SSO 打通
- v1.2.0：计费 + 配额上线 → 具备 SaaS 雏形

---

*本蓝图随产品演进而迭代。*
