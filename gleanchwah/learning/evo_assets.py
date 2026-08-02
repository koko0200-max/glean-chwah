"""EvoAssets — A3 进化资产。

借鉴 ABot-AgentOS §4.1 的 evolutionary assets：
技能/提示词/配置随使用自动进化，版本化+可回滚+门控确认。

融合 B3 自进化触发机制（AutoClaw）：
关键词触发 + 自动检测 + 审批 + 高质量进化。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class AssetKind(StrEnum):
    skill = "skill"
    prompt = "prompt"
    config = "config"


@dataclass
class EvoAsset:
    """一个可进化资产。"""

    name: str
    kind: AssetKind
    content: str
    version: int = 1
    created_at: datetime = field(default_factory=datetime.now)
    provenance: str = ""  # 来源追踪
    gate_passed: bool = False  # 是否通过门控确认

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind.value,
            "content": self.content,
            "version": self.version,
            "created_at": self.created_at.isoformat(),
            "provenance": self.provenance,
            "gate_passed": self.gate_passed,
        }


@dataclass
class EvoAssetVersion:
    """资产的历史版本（用于回滚）。"""

    version: int
    content: str
    timestamp: datetime = field(default_factory=datetime.now)
    reason: str = ""


# B3 自进化触发关键词
_TRIGGER_KEYWORDS = {"以后", "记住", "永远", "always", "remember", "from now on"}


class EvoAssetManager:
    """管理可进化资产，支持版本化+回滚+门控。

    Usage::

        manager = EvoAssetManager(store_dir=Path(".evo_assets"))
        manager.evolve("my_skill", AssetKind.skill, new_content, reason="user correction")
        asset = manager.get("my_skill")
        manager.rollback("my_skill")  # 回滚到上一版本
    """

    def __init__(self, store_dir: Path | None = None) -> None:
        self._store_dir = store_dir
        self._assets: dict[str, EvoAsset] = {}
        self._history: dict[str, list[EvoAssetVersion]] = {}
        if store_dir:
            store_dir.mkdir(parents=True, exist_ok=True)
            self._load()

    def evolve(
        self,
        name: str,
        kind: AssetKind,
        new_content: str,
        reason: str = "",
        gate_check: Any = None,
    ) -> EvoAsset | None:
        """进化一个资产（创建或更新）。

        Args:
            name: 资产名称
            kind: 资产类型
            new_content: 新内容
            reason: 进化原因
            gate_check: 门控函数，返回 bool。None 表示跳过门控

        Returns:
            进化后的 EvoAsset，门控未通过返回 None
        """
        # 门控确认
        if gate_check is not None:
            try:
                if not gate_check(name, new_content):
                    logger.info("Evolution of %s blocked by gate", name)
                    return None
            except Exception as ge:
                logger.warning("Gate check error: %s, blocking evolution", ge)
                return None

        old = self._assets.get(name)
        version = (old.version + 1) if old else 1

        # 保存历史
        if old:
            self._history.setdefault(name, []).append(
                EvoAssetVersion(version=old.version, content=old.content, reason=reason)
            )

        asset = EvoAsset(
            name=name,
            kind=kind,
            content=new_content,
            version=version,
            provenance=reason,
            gate_passed=True,
        )
        self._assets[name] = asset
        self._save()
        logger.info("Evolved %s to v%d: %s", name, version, reason)
        return asset

    def get(self, name: str) -> EvoAsset | None:
        return self._assets.get(name)

    def rollback(self, name: str) -> EvoAsset | None:
        """回滚到上一版本。"""
        hist = self._history.get(name, [])
        if not hist:
            return None
        prev = hist.pop()
        asset = self._assets.get(name)
        if asset:
            asset.version = prev.version
            asset.content = prev.content
            self._save()
            logger.info("Rolled back %s to v%d", name, prev.version)
        return asset

    def list_assets(self, kind: AssetKind | None = None) -> list[EvoAsset]:
        if kind is None:
            return list(self._assets.values())
        return [a for a in self._assets.values() if a.kind == kind]

    # B3 自进化触发检测

    @staticmethod
    def should_trigger_by_keyword(text: str) -> bool:
        """关键词触发：检测用户输入是否包含长期意图关键词。"""
        text_lower = text.lower()
        return any(kw in text_lower for kw in _TRIGGER_KEYWORDS)

    @staticmethod
    def should_trigger_by_failure(
        tool_call_count: int,
        failure_count: int,
        threshold: int = 3,
    ) -> bool:
        """自动检测：大量工具调用或多次失败重试后触发。"""
        return failure_count >= threshold or tool_call_count >= 10

    def _load(self) -> None:
        if not self._store_dir:
            return
        assets_file = self._store_dir / "assets.json"
        if assets_file.exists():
            try:
                data = json.loads(assets_file.read_text(encoding="utf-8"))
                for item in data.get("assets", []):
                    kind = AssetKind(item["kind"])
                    asset = EvoAsset(
                        name=item["name"],
                        kind=kind,
                        content=item["content"],
                        version=item["version"],
                        provenance=item.get("provenance", ""),
                        gate_passed=item.get("gate_passed", False),
                    )
                    self._assets[asset.name] = asset
            except Exception as e:
                logger.warning("Failed to load evo assets: %s", e)

    def _save(self) -> None:
        if not self._store_dir:
            return
        assets_file = self._store_dir / "assets.json"
        try:
            data = {"assets": [a.to_dict() for a in self._assets.values()]}
            assets_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            logger.warning("Failed to save evo assets: %s", e)


__all__ = [
    "EvoAssetManager",
    "EvoAsset",
    "EvoAssetVersion",
    "AssetKind",
]
