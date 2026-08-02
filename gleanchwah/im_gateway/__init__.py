"""IM Gateway — bridge instant-messaging platforms to the GleanChwah agent loop.

Design:
  Platform → IMGateway → MessageRouter → AgentPipeline → Reply back
                     ↑
               (WebSocket / Webhook / Polling)

                      ┌─ VoiceAdapter (Ears + Mouth)
  Text pipeline ───────┤
                      └─ KokoroTTS / FasterWhisperASR (local, no network)

Current adapters:
  - WeChat Work (企业微信) — webhook callback + message push
  - Voice (Ears + Mouth) — local ASR via faster-whisper, local TTS via kokoro-onnx
  - [P2] DingTalk (钉钉) — stream callback
  - [P2] Feishu / Lark (飞书) — event subscription
  - [P2] QQ Bot — WebSocket gateway

The gateway is intentionally **lazy-import** — no platform SDK is required at install time.
Each adapter is loaded only when its platform is configured.
"""

from __future__ import annotations

from .base import (
    GatewayError,
    IMAdapter,
    IncomingMessage,
    MessageRouter,
    OutgoingMessage,
    PlatformConfig,
)
from .voice import (
    BackendNotAvailable,
    FasterWhisperASR,
    KokoroTTS,
    VoiceAdapter,
    VoiceError,
    VoicePipeline,
)

__all__ = [
    "GatewayError",
    "IMAdapter",
    "IncomingMessage",
    "MessageRouter",
    "OutgoingMessage",
    "PlatformConfig",
    "VoiceAdapter",
    "VoicePipeline",
    "VoiceError",
    "BackendNotAvailable",
    "KokoroTTS",
    "FasterWhisperASR",
]
