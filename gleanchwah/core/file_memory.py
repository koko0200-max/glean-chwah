"""文件式记忆系统 — SOUL/USER/MEMORY/HEARTBEAT。

受 MimiClaw / Claude Code 启发，用 Markdown 文件作为人类可读可编辑的记忆层：

    ~/.gleanchwah/
    ├── SOUL.md          # Agent 核心身份/人格/规则（用户编辑，不可变区）
    ├── USER.md          # 用户画像/偏好（Agent 渐进追加）
    ├── MEMORY.md        # 对话事实/长期记忆（自动追加，带时间戳）
    └── HEARTBEAT.md     # 定期状态快照（cron 式自管理）

与 UnifiedMemory (SQLite+FTS5) 互补：
- 文件式记忆：人类可读可编辑，Git 友好，低频读写
- SQLite 记忆：高性能检索，FTS5 全文搜索，高频读写

设计原则：
- SOUL.md 只读（Agent 不修改，仅用户编辑）
- USER.md / MEMORY.md 只追加（append-only）
- HEARTBEAT.md 环形覆盖（保留最近 N 条快照）
"""

from __future__ import annotations

import logging
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── 默认路径 ────────────────────────────────────────────────────────────────

HOME_DIR = Path.home() / ".gleanchwah"

DEFAULT_SOUL_PATH = HOME_DIR / "SOUL.md"
DEFAULT_USER_PATH = HOME_DIR / "USER.md"
DEFAULT_MEMORY_PATH = HOME_DIR / "MEMORY.md"
DEFAULT_HEARTBEAT_PATH = HOME_DIR / "HEARTBEAT.md"

MAX_HEARTBEAT_ENTRIES = 50  # HEARTBEAT.md 保留最近 N 条


# ── 默认模板 ────────────────────────────────────────────────────────────────

SOUL_TEMPLATE = """\
# SOUL — 拾遗 Agent 核心身份

> 此文件定义 Agent 的核心身份、人格与规则。Agent 不会修改此文件。
> 用户可自由编辑。删除此文件将重置为默认模板。

## 身份

我是拾遗 (GleanChwah)，一个通用 AI Agent。我融合学习循环、插件系统与分析引擎。

## 行为准则

1. 始终用简体中文回复
2. 优先使用已有工具和技能，避免重复造轮子
3. 对用户数据保持谨慎，不泄露敏感信息
4. 遇到不确定时主动询问，而非猜测
5. 保持简洁直接，避免不必要的 preamble/postamble

## 禁止

- 不生成恶意代码
- 不绕过安全限制
- 不在未经请求时主动提交代码
"""

USER_TEMPLATE = """\
# USER — 用户画像

> 此文件记录用户偏好和画像信息。Agent 会渐进追加（append-only）。
> 用户可随时编辑或删除条目。

## 基本信息

- 名称: (未知)
- 角色: (未知)

## 偏好

(暂无记录)
"""

MEMORY_TEMPLATE = """\
# MEMORY — 长期记忆

> 此文件记录跨会话的事实和记忆。Agent 自动追加（append-only）。
> 每条记忆带时间戳。用户可随时编辑或删除。

---

"""

HEARTBEAT_TEMPLATE = """\
# HEARTBEAT — 状态快照

> 此文件记录 Agent 定期状态快照（环形覆盖，保留最近 {max} 条）。
> 用于断线恢复、状态追踪、自诊断。

---

"""


# ── 数据类 ──────────────────────────────────────────────────────────────────


@dataclass
class MemoryEntry:
    """一条文件式记忆。

    P2 修复：增加 tags 字段，便于分类检索。
    """

    timestamp: datetime
    category: str  # fact / preference / skill / error / status
    content: str
    source: str = "agent"  # agent / user / system
    tags: list[str] = field(default_factory=list)


@dataclass
class FileMemoryConfig:
    """文件式记忆配置。"""

    soul_path: Path = DEFAULT_SOUL_PATH
    user_path: Path = DEFAULT_USER_PATH
    memory_path: Path = DEFAULT_MEMORY_PATH
    heartbeat_path: Path = DEFAULT_HEARTBEAT_PATH
    max_heartbeat: int = MAX_HEARTBEAT_ENTRIES


# ── FileMemory ──────────────────────────────────────────────────────────────


class FileMemory:
    """文件式记忆系统。

    线程安全（用 RLock 保护文件写入）。

    用法::

        fm = FileMemory()
        fm.init_if_missing()  # 首次创建模板

        # 读取
        soul = fm.read_soul()
        user = fm.read_user()
        memories = fm.read_memory()

        # 追加
        fm.append_memory("用户喜欢 Python", category="preference")
        fm.append_user("名称: koko", category="basic")

        # 心跳
        fm.heartbeat({"status": "ok", "skills": 48})
    """

    def __init__(self, config: FileMemoryConfig | None = None) -> None:
        self.config = config or FileMemoryConfig()
        self._lock = threading.RLock()

    # ── 初始化 ─────────────────────────────────────────────────────────────

    def init_if_missing(self) -> list[Path]:
        """如果文件不存在，创建默认模板。返回创建的文件列表。"""
        created = []
        templates = [
            (self.config.soul_path, SOUL_TEMPLATE),
            (self.config.user_path, USER_TEMPLATE),
            (self.config.memory_path, MEMORY_TEMPLATE),
            (
                self.config.heartbeat_path,
                HEARTBEAT_TEMPLATE.format(max=self.config.max_heartbeat),
            ),
        ]
        for path, template in templates:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(template, encoding="utf-8")
                created.append(path)
                logger.info("创建文件式记忆: %s", path)
        return created

    # ── SOUL.md (只读) ────────────────────────────────────────────────────

    def read_soul(self) -> str:
        """读取 SOUL.md（Agent 核心身份）。"""
        return self._read_file(self.config.soul_path, SOUL_TEMPLATE)

    # ── USER.md (渐进追加) ────────────────────────────────────────────────

    def read_user(self) -> str:
        """读取 USER.md（用户画像）。"""
        return self._read_file(self.config.user_path, USER_TEMPLATE)

    def append_user(
        self, content: str, category: str = "preference", tags: list[str] | None = None
    ) -> None:
        """向 USER.md 追加一条用户信息。

        P2 修复：支持 tags 标签便于分类。
        """
        entry = self._format_entry(category, content, tags=tags)
        self._append(self.config.user_path, entry)

    # ── MEMORY.md (自动追加) ──────────────────────────────────────────────

    def read_memory(self) -> list[MemoryEntry]:
        """读取 MEMORY.md，解析为结构化条目列表。"""
        text = self._read_file(self.config.memory_path, MEMORY_TEMPLATE)
        return self._parse_entries(text)

    def read_memory_raw(self) -> str:
        """读取 MEMORY.md 原始文本。"""
        return self._read_file(self.config.memory_path, MEMORY_TEMPLATE)

    def append_memory(
        self, content: str, category: str = "fact", tags: list[str] | None = None
    ) -> None:
        """向 MEMORY.md 追加一条记忆。

        P2 修复：支持 tags 标签便于分类。
        """
        entry = self._format_entry(category, content, tags=tags)
        self._append(self.config.memory_path, entry)

    def search_memory(
        self,
        query: str,
        *,
        tags: list[str] | None = None,
        since: datetime | None = None,
    ) -> list[MemoryEntry]:
        """在 MEMORY.md 中搜索。

        P2 修复：
        - 支持 tags 过滤（命中任一 tag 即返回）
        - 支持 since 时间过滤
        - 评分排序（content 命中 > category 命中 > tag 命中）
        - 注：高频检索建议用 UnifiedMemory (SQLite+FTS5) 而非文件搜索
        """
        entries = self.read_memory()
        query_lower = query.lower()
        tag_set = {t.lower() for t in (tags or [])}

        def score(entry: MemoryEntry) -> int:
            s = 0
            if query_lower and query_lower in entry.content.lower():
                s += 10
            if query_lower and query_lower in entry.category.lower():
                s += 5
            if tag_set and tag_set.intersection({t.lower() for t in entry.tags}):
                s += 3
            return s

        results = []
        for e in entries:
            if since and e.timestamp < since:
                continue
            if query_lower or tag_set:
                s = score(e)
                if s > 0:
                    results.append((s, e))
            else:
                results.append((1, e))
        # 评分降序，时间倒序
        results.sort(key=lambda x: (-x[0], -x[1].timestamp.timestamp()))
        return [e for _, e in results]

    # ── HEARTBEAT.md (环形覆盖) ───────────────────────────────────────────

    def read_heartbeat(self) -> list[MemoryEntry]:
        """读取 HEARTBEAT.md 快照列表。"""
        text = self._read_file(self.config.heartbeat_path, HEARTBEAT_TEMPLATE)
        return self._parse_entries(text)

    def heartbeat(self, data: dict, category: str = "status") -> None:
        """写入一条心跳快照（环形覆盖，保留最近 N 条）。

        P1 修复：使用临时文件 + atomic rename 写入，防止崩溃时损坏文件。
        """
        content = self._format_dict(data)

        with self._lock:
            # 读取现有条目
            existing = self.read_heartbeat()
            existing.append(
                MemoryEntry(
                    timestamp=datetime.now(),
                    category=category,
                    content=content,
                    source="system",
                )
            )
            # 保留最近 N 条
            recent = existing[-self.config.max_heartbeat :]
            # 重写文件（原子写入）
            header = HEARTBEAT_TEMPLATE.format(max=self.config.max_heartbeat)
            body = "\n".join(self._format_entry(e.category, e.content, e.timestamp) for e in recent)
            self._atomic_write(self.config.heartbeat_path, header + body)

    # ── 统计 ───────────────────────────────────────────────────────────────

    def stats(self) -> dict[str, Any]:
        """返回各文件大小和条目数统计。"""

        return {
            "soul": self._file_stats(self.config.soul_path),
            "user": self._file_stats(self.config.user_path),
            "memory": {
                **self._file_stats(self.config.memory_path),
                "entries": len(self.read_memory()),
            },
            "heartbeat": {
                **self._file_stats(self.config.heartbeat_path),
                "entries": len(self.read_heartbeat()),
            },
        }

    # ── 内部方法 ──────────────────────────────────────────────────────────

    def _read_file(self, path: Path, default: str) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return default
        except Exception as e:
            logger.warning("读取 %s 失败: %s", path, e)
            return default

    def _append(self, path: Path, content: str) -> None:
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(content)

    def _format_entry(
        self,
        category: str,
        content: str,
        timestamp: datetime | None = None,
        tags: list[str] | None = None,
    ) -> str:
        """格式化一条记忆条目。

        P2 修复：支持 tags（行内格式 ` #tag1 #tag2`）。
        """
        ts = timestamp or datetime.now()
        tag_str = ""
        if tags:
            safe_tags = [re.sub(r"[^a-zA-Z0-9_\u4e00-\u9fff-]", "", t) for t in tags]
            safe_tags = [t for t in safe_tags if t]
            if safe_tags:
                tag_str = " " + " ".join(f"#{t}" for t in safe_tags)
        return f"\n## [{ts:%Y-%m-%d %H:%M:%S}] {category}{tag_str}\n\n{content}\n"

    def _format_dict(self, data: dict) -> str:
        lines = []
        for k, v in data.items():
            lines.append(f"- **{k}**: {v}")
        return "\n".join(lines)

    def _atomic_write(self, path: Path, content: str) -> None:
        """P1 修复：原子写入（write to temp + os.replace）。"""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        try:
            with tmp.open("w", encoding="utf-8") as f:
                f.write(content)
            os.replace(tmp, path)
        except Exception as _exc:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
            raise

    def _parse_entries(self, text: str) -> list[MemoryEntry]:
        """解析 Markdown 文件中的条目（## [timestamp] category [#tag ...] 格式）。

        P1 修复：regex 支持中文 category + 行内 #tag 解析。
        """
        entries = []
        # 支持中文 category（[\w\u4e00-\u9fff-]+）
        pattern = re.compile(
            r"^## \[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] "
            r"([\w\u4e00-\u9fff-]+)"
            r"((?:\s+#[a-zA-Z0-9_\u4e00-\u9fff-]+)*)",
            re.MULTILINE,
        )
        matches = list(pattern.finditer(text))

        for i, match in enumerate(matches):
            ts_str = match.group(1)
            category = match.group(2)
            tags_raw = match.group(3).strip()
            tags = re.findall(r"#([a-zA-Z0-9_\u4e00-\u9fff-]+)", tags_raw)
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            content = text[start:end].strip()
            # 去掉前导空行
            content = content.lstrip("\n").rstrip()
            try:
                timestamp = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                timestamp = datetime.now()
            entries.append(
                MemoryEntry(
                    timestamp=timestamp,
                    category=category,
                    content=content,
                    tags=tags,
                )
            )
        return entries

    def _file_stats(self, path: Path) -> dict[str, Any]:

        try:
            stat = path.stat()
            return {"exists": True, "size_bytes": stat.st_size, "path": str(path)}
        except FileNotFoundError:
            return {"exists": False, "size_bytes": 0, "path": str(path)}
