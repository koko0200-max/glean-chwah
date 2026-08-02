"""Voice Adapter — Ears (ASR) + Mouth (TTS) for IM Gateway.

Inspired by AIRI's ``unspeech`` layer: a unified interface that makes
speech I/O pluggable, with always-available local backends.

Design::

    VoiceAdapter.listen(bytes) -> str   (ASR: audio → text)
    VoiceAdapter.speak(str)   -> bytes  (TTS: text → audio)

Backends are **lazy-import** — install ``kokoro-onnx`` for local TTS,
``faster-whisper`` for local ASR, or configure cloud alternatives via env.

Usage::

    from gleanchwah.im_gateway.voice import KokoroTTS, FasterWhisperASR

    tts = KokoroTTS(voice="af_heart")          # pip install kokoro-onnx
    asr = FasterWhisperASR(model_size="tiny")  # pip install faster-whisper

    audio = tts.speak("你好，我是拾遗")
    text  = asr.listen(audio_bytes)
"""

from __future__ import annotations

import io
import logging
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


# ── Errors ────────────────────────────────────────────────────────────


class VoiceError(Exception):
    """Base error for voice adapter failures."""


class BackendNotAvailable(VoiceError):
    """Raised when a backend dependency is not installed."""


# ── Abstract base ──────────────────────────────────────────────────────


class VoiceAdapter(ABC):
    """Unified speech I/O adapter — Ears + Mouth.

    Each adapter provides both ``listen`` (ASR) and ``speak`` (TTS).
    Implementations can be local (Kokoro, Whisper) or cloud (Azure, ElevenLabs).
    """

    @abstractmethod
    def listen(self, audio_bytes: bytes) -> str:
        """Convert audio bytes to text. Raise VoiceError on failure."""

    @abstractmethod
    def speak(self, text: str) -> bytes:
        """Convert text to audio bytes (WAV format recommended). Raise VoiceError on failure."""

    def speak_to_file(self, text: str, path: str) -> None:
        """Convenience: speak to a file on disk."""
        data = self.speak(text)
        with open(path, "wb") as f:
            f.write(data)

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable backend identifier."""


# ── Kokoro TTS (local, no network) ────────────────────────────────────


class KokoroTTS(VoiceAdapter):
    """Local TTS via kokoro-onnx — zero network, runs on CPU.

    Install: ``pip install kokoro-onnx soundfile``

    Kokoro ships ~10 voices (``af_heart``, ``am_adam``, ``bf_emma``, etc.).
    Default: ``af_heart`` (American female, warm tone).
    """

    def __init__(self, voice: str = "af_heart", lang: str = "a") -> None:
        self._voice = voice
        self._lang = lang
        self._pipeline = None

    @property
    def name(self) -> str:
        return f"kokoro-{self._voice}"

    def _ensure_loaded(self) -> None:
        if self._pipeline is not None:
            return
        try:
            from kokoro_onnx import Kokoro
        except ImportError:
            raise BackendNotAvailable(
                "kokoro-onnx is not installed. Run: pip install kokoro-onnx soundfile"
            ) from None
        self._pipeline = Kokoro(self._voice, lang=self._lang)

    def speak(self, text: str) -> bytes:
        self._ensure_loaded()
        if self._pipeline is None:
            raise VoiceError("TTS pipeline failed to load")
        import soundfile as sf

        samples, sample_rate = self._pipeline.create(text, voice=self._voice, speed=1.0)
        buf = io.BytesIO()
        sf.write(buf, samples, sample_rate, format="WAV")
        return buf.getvalue()

    def listen(self, audio_bytes: bytes) -> str:
        raise VoiceError("KokoroTTS is TTS-only; use FasterWhisperASR for ASR")


# ── Faster-Whisper ASR (local, no network) ────────────────────────────


class FasterWhisperASR(VoiceAdapter):
    """Local ASR via faster-whisper — CTranslate2 backend, fast on CPU.

    Install: ``pip install faster-whisper``

    Model sizes: ``tiny`` (~75 MB), ``base`` (~145 MB), ``small`` (~480 MB),
    ``medium`` (~1.5 GB), ``large-v3`` (~2.9 GB). First call downloads the
    model from HuggingFace (one-time).
    """

    def __init__(self, model_size: str = "tiny", language: str = "zh") -> None:
        self._model_size = model_size
        self._language = language
        self._model = None

    @property
    def name(self) -> str:
        return f"whisper-{self._model_size}"

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise BackendNotAvailable(
                "faster-whisper is not installed. Run: pip install faster-whisper"
            ) from None
        self._model = WhisperModel(self._model_size, device="cpu", compute_type="int8")

    def listen(self, audio_bytes: bytes) -> str:
        self._ensure_loaded()
        if self._model is None:
            raise VoiceError("ASR model failed to load")
        import soundfile as sf

        buf = io.BytesIO(audio_bytes)
        audio, sample_rate = sf.read(buf, dtype="float32")
        # Mono-channel if stereo
        if audio.ndim > 1:
            audio = audio.mean(axis=1)

        segments, _info = self._model.transcribe(
            audio, language=self._language if self._language else None, beam_size=5
        )
        texts = [seg.text for seg in segments]
        return " ".join(texts).strip()

    def speak(self, text: str) -> bytes:
        raise VoiceError("FasterWhisperASR is ASR-only; use KokoroTTS for TTS")


# ── Composite: ears + mouth in one adapter ────────────────────────────


class VoicePipeline:
    """Combine separate ASR and TTS adapters into one pipeline."""

    def __init__(self, ears: VoiceAdapter, mouth: VoiceAdapter) -> None:
        self.ears = ears
        self.mouth = mouth

    def listen(self, audio_bytes: bytes) -> str:
        return self.ears.listen(audio_bytes)

    def speak(self, text: str) -> bytes:
        return self.mouth.speak(text)

    @property
    def name(self) -> str:
        return f"{self.ears.name}+{self.mouth.name}"
