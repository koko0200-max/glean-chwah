"""Voice Adapter tests — ABC contract, Kokoro/FasterWhisper lazy-load, VoicePipeline.

All tests use mock audio data; no real speech recognition or TTS is performed.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.im_gateway.voice import (
    BackendNotAvailable,
    FasterWhisperASR,
    KokoroTTS,
    VoiceAdapter,
    VoiceError,
    VoicePipeline,
)

# ── Fake adapter for contract tests ───────────────────────────────────


class FakeVoice(VoiceAdapter):
    """Deterministic adapter for testing."""

    def __init__(self, name: str = "fake", echo: str = "hello") -> None:
        self._name = name
        self._echo = echo
        self.listen_calls: list[bytes] = []
        self.speak_calls: list[str] = []

    @property
    def name(self) -> str:
        return self._name

    def listen(self, audio_bytes: bytes) -> str:
        self.listen_calls.append(audio_bytes)
        return self._echo

    def speak(self, text: str) -> bytes:
        self.speak_calls.append(text)
        return text.encode("utf-8")


# ── ABC contract ──────────────────────────────────────────────────────


class TestVoiceAdapterContract:
    def test_fake_listen_returns_echo(self):
        v = FakeVoice(echo="你好")
        result = v.listen(b"fake audio")
        assert result == "你好"
        assert len(v.listen_calls) == 1

    def test_fake_speak_returns_bytes(self):
        v = FakeVoice()
        result = v.speak("hi")
        assert result == b"hi"

    def test_speak_to_file(self, tmp_path):
        v = FakeVoice(echo="test")
        path = tmp_path / "out.wav"
        v.speak_to_file("hello world", str(path))
        assert path.read_bytes() == b"hello world"


# ── KokoroTTS lazy-load ───────────────────────────────────────────────


class TestKokoroTTS:
    def test_name(self):
        tts = KokoroTTS(voice="af_heart")
        assert tts.name == "kokoro-af_heart"

    def test_uninstalled_raises_backend_not_available(self):
        tts = KokoroTTS()
        with (
            patch.dict("sys.modules", {"kokoro_onnx": None}),
            pytest.raises(BackendNotAvailable, match="kokoro-onnx"),
        ):
            tts.speak("hello")

    def test_speak_with_mock(self):
        """Smoke test with mocked kokoro pipeline and soundfile."""
        from unittest.mock import MagicMock, patch

        tts = KokoroTTS()
        import numpy as np

        fake_samples = np.zeros(24000, dtype=np.float32)
        mock_pipeline = MagicMock()
        mock_pipeline.create.return_value = (fake_samples, 24000)

        mock_sf = MagicMock()

        with patch.object(tts, "_ensure_loaded"), patch.dict("sys.modules", {"soundfile": mock_sf}):
            tts._pipeline = mock_pipeline
            result = tts.speak("hello")
            assert isinstance(result, bytes)
            mock_pipeline.create.assert_called_once_with("hello", voice="af_heart", speed=1.0)


# ── FasterWhisperASR lazy-load ────────────────────────────────────────


class TestFasterWhisperASR:
    def test_name(self):
        asr = FasterWhisperASR(model_size="tiny")
        assert asr.name == "whisper-tiny"

    def test_uninstalled_raises_backend_not_available(self):
        asr = FasterWhisperASR()
        with (
            patch.dict("sys.modules", {"faster_whisper": None}),
            pytest.raises(BackendNotAvailable, match="faster-whisper"),
        ):
            asr.listen(b"audio")

    def test_speak_raises_voice_error(self):
        asr = FasterWhisperASR()
        with pytest.raises(VoiceError, match="ASR-only"):
            asr.speak("hello")

    def test_listen_with_mock(self):
        """Smoke test with mocked whisper model — generates WAV without soundfile."""
        asr = FasterWhisperASR()
        import io as _io
        import struct

        import numpy as np

        # Generate a minimal valid WAV in memory (pure stdlib, no soundfile dependency)
        n_samples = 16000
        samples = np.zeros(n_samples, dtype=np.float32)
        raw_pcm = (samples * 32767).astype(np.int16).tobytes()
        buf = _io.BytesIO()
        # RIFF header
        data_size = len(raw_pcm)
        buf.write(b"RIFF")
        buf.write(struct.pack("<I", 36 + data_size))
        buf.write(b"WAVE")
        buf.write(b"fmt ")
        buf.write(struct.pack("<IHHIIHH", 16, 1, 1, 16000, 16000 * 2, 2, 16))
        buf.write(b"data")
        buf.write(struct.pack("<I", data_size))
        buf.write(raw_pcm)
        wav_bytes = buf.getvalue()

        mock_model = MagicMock()
        mock_segment = MagicMock()
        mock_segment.text = "你好世界"
        mock_model.transcribe.return_value = ([mock_segment], {"language": "zh"})

        mock_sf = MagicMock()
        mock_sf.read.return_value = (np.zeros(16000, dtype=np.float32), 16000)

        with patch.object(asr, "_ensure_loaded"), patch.dict("sys.modules", {"soundfile": mock_sf}):
            asr._model = mock_model
            result = asr.listen(wav_bytes)
            assert result == "你好世界"


# ── VoicePipeline ─────────────────────────────────────────────────────


class TestVoicePipeline:
    def test_pipeline_combines_ears_and_mouth(self):
        ears = FakeVoice(name="whisper-tiny", echo="你说了什么")
        mouth = FakeVoice(name="kokoro-af_heart", echo="pcm")
        pipe = VoicePipeline(ears=ears, mouth=mouth)
        assert pipe.name == "whisper-tiny+kokoro-af_heart"
        assert pipe.listen(b"hi") == "你说了什么"
        assert pipe.speak("hello") == b"hello"  # FakeVoice.speak encodes text as utf-8

    def test_pipeline_separate_calls(self):
        ears = FakeVoice(name="a", echo="x")
        mouth = FakeVoice(name="b", echo="y")
        pipe = VoicePipeline(ears=ears, mouth=mouth)
        pipe.listen(b"audio")
        pipe.speak("text")
        assert len(ears.listen_calls) == 1
        assert len(mouth.speak_calls) == 1
