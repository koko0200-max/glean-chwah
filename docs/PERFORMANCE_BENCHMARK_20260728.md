# 性能基准测试报告

> **日期**: 2026-07-28  
> **环境**: Windows 11, Python 3.12.10, FastAPI + uvicorn  

## REST API 并发性能

```
环境: 本机 venv, uvicorn 单进程, FastAPI + CORS + Audit 中间件
工具: urllib + ThreadPoolExecutor(10 workers)
负载: 300 并发请求 (6 endpoints × 50 iterations)

结果:
  300/300 OK (0 err) in 0.83s
  RPS: 359.3
  Avg latency: ~2.8ms/request
```

| 端点 | 并发 | 成功率 | 均延迟 |
|------|:---:|:-----:|:------:|
| GET /api/health | 50 | 100% | ~2ms |
| GET /api/skills | 50 | 100% | ~4ms |
| GET /api/agents | 50 | 100% | ~3ms |
| GET /api/kits | 50 | 100% | ~3ms |
| GET /api/config | 50 | 100% | ~2ms |
| GET /api/plugins | 50 | 100% | ~3ms |

## FSM 轨迹写入开销

```
环境: in-process, 共享 Blackboard
测试: 100 个完整生命周期 (PARSING→DISPATCHING→EXECUTING→COMPLETED)

结果:
  100 cycles: 1.6ms total
  Per cycle:  0.016ms (16μs)
  
结论: FSM 轨迹写入开销可忽略不计 (<0.02ms/次)
```

## 启动性能

```
FastAPI 启动: ~3s (含 29 技能注册 + jieba 加载)
Python import: ~0.5s
首请求延迟: <5ms
```

## 多 Agent 并行执行

```
环境: OrchestratorAgent + 8 agents
并行模式: asyncio.gather + ThreadPoolExecutor
资源竞争: 共享 Blackboard (thread-safe) + SQLite WAL

已知保护:
- Agent.run() 拒绝重入 (RuntimeError: "Agent is already running")
- SQLite WAL 模式 (并发读, 串行写)
- Blackboard 命名空间隔离 (每 task 独立 namespace)
```
