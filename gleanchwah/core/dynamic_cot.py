"""DynamicCoT — D1 动态思维链。

借鉴 D3D-VLP §3.1 的 dynamic chain-of-thought：
CoT 步骤可记忆、可复用，而非每次重新推理。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class CoTEntry:
    """一条思维链记录。"""

    query: str
    steps: list[str]
    conclusion: str
    timestamp: datetime = field(default_factory=datetime.now)
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "steps": self.steps,
            "conclusion": self.conclusion,
            "timestamp": self.timestamp.isoformat(),
            "tags": self.tags,
        }


class DynamicCoT:
    """动态思维链：持久化+检索+模板化。

    Usage::

        cot = DynamicCoT(store_dir=Path(".cot_store"))
        cot.record("How to sort?", ["1. Compare elements", "2. Swap if needed"], "Use quicksort")
        similar = cot.retrieve("sorting algorithm")
    """

    def __init__(self, store_dir: Path | None = None) -> None:
        self._store_dir = store_dir
        self._entries: list[CoTEntry] = []
        self._templates: dict[str, list[str]] = {}
        if store_dir:
            store_dir.mkdir(parents=True, exist_ok=True)
            self._load()

    def record(
        self,
        query: str,
        steps: list[str],
        conclusion: str,
        tags: list[str] | None = None,
    ) -> CoTEntry:
        """记录一条思维链。"""
        entry = CoTEntry(query=query, steps=steps, conclusion=conclusion, tags=tags or [])
        self._entries.append(entry)
        self._extract_template(steps)
        self._save()
        return entry

    def retrieve(self, query: str, limit: int = 3) -> list[CoTEntry]:
        """检索相似历史 CoT。"""
        scored: list[tuple[float, CoTEntry]] = []
        query_lower = query.lower()
        for entry in self._entries:
            score = sum(1 for word in query_lower.split() if word in entry.query.lower())
            if score > 0:
                scored.append((score, entry))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [e for _, e in scored[:limit]]

    def get_templates(self) -> dict[str, list[str]]:
        """获取提取的 CoT 模板。"""
        return dict(self._templates)

    def _extract_template(self, steps: list[str]) -> None:
        """从步骤中提取可复用模板。"""
        if len(steps) < 2:
            return
        key = f"template_{len(steps)}_steps"
        if key not in self._templates:
            self._templates[key] = steps

    def _load(self) -> None:
        if not self._store_dir:
            return
        f = self._store_dir / "cot.json"
        if f.exists():
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                for item in data.get("entries", []):
                    entry = CoTEntry(
                        query=item["query"],
                        steps=item["steps"],
                        conclusion=item["conclusion"],
                        tags=item.get("tags", []),
                    )
                    self._entries.append(entry)
            except Exception as e:
                logger.warning("Failed to load CoT: %s", e)

    def _save(self) -> None:
        if not self._store_dir:
            return
        f = self._store_dir / "cot.json"
        try:
            data = {"entries": [e.to_dict() for e in self._entries]}
            f.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            logger.warning("Failed to save CoT: %s", e)


__all__ = ["DynamicCoT", "CoTEntry"]
