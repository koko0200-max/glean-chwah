"""Sana 图像生成适配器。

通过 HTTP API 调用 NVIDIA Sana 图像生成服务。
Sana 是轻量级文本到图像生成模型，支持 1024x1024 输出。

状态：预留适配器插槽。集成需要 Sana 模型部署（本地或远程 API）。

用法::

    adapter = SanaAdapter(base_url="http://localhost:8391")
    image = await adapter.generate("a cute cat sitting on a desk")
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class SanaAdapter:
    """Sana 图像生成 API 适配器。

    Args:
        base_url: Sana 服务地址（默认 http://localhost:8391）。
        timeout: 请求超时（秒），默认 120。
    """

    def __init__(
        self,
        base_url: str = "http://localhost:8391",
        timeout: float = 120.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._available = False
        self._check_availability()

    def _check_availability(self) -> None:
        """检测 Sana 服务是否可用。"""
        try:
            import urllib.request

            req = urllib.request.Request(
                f"{self._base_url}/health",
                method="GET",
            )
            # nosec B310 — configured service URL (self._base_url), internal health check
            urllib.request.urlopen(req, timeout=3)
            self._available = True
            logger.debug("SanaAdapter: service available at %s", self._base_url)
        except Exception as _exc:
            logger.debug(
                "SanaAdapter: service not available at %s (reserved slot)",
                self._base_url,
            )

    @property
    def available(self) -> bool:
        return self._available

    async def generate(
        self,
        prompt: str,
        negative_prompt: str = "",
        width: int = 1024,
        height: int = 1024,
        steps: int = 20,
        seed: int | None = None,
    ) -> bytes | None:
        """生成图像。

        Args:
            prompt: 正向提示词。
            negative_prompt: 负向提示词。
            width: 图像宽度。
            height: 图像高度。
            steps: 采样步数。
            seed: 随机种子。

        Returns:
            图像字节数据（PNG），不可用时返回 None。
        """
        if not self._available:
            logger.warning("SanaAdapter: service not available")
            return None

        try:
            import json
            import urllib.request

            body = json.dumps(
                {
                    "prompt": prompt,
                    "negative_prompt": negative_prompt,
                    "width": width,
                    "height": height,
                    "num_inference_steps": steps,
                    "seed": seed or -1,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"{self._base_url}/generate",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            resp = urllib.request.urlopen(req, timeout=self._timeout)
            return resp.read()
        except Exception as e:
            logger.warning("SanaAdapter: generate failed: %s", e)
            return None
