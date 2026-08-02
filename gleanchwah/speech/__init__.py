"""Speech interaction — TTS + STT for GleanChwah desktop.

Provides:
    - ``TTS.convert(text) → audio_bytes``  (text to speech)
    - ``STT.transcribe(audio_bytes) → text`` (speech to text)

Both degrade gracefully when optional dependencies are missing:
    - TTS falls back to edge-tts or pyttsx3
    - STT requires whisper or speech_recognition

Architecture:
    Uses platform-native TTS where possible (Windows SAPI / macOS say / Linux espeak),
    with cloud-based STT (OpenAI Whisper) as the primary path.
"""

from __future__ import annotations

import logging
import os
import platform
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


class TTS:
    """Text-to-speech converter.  Prefers edge-tts, falls back to OS-native."""

    def __init__(self, voice: str = "zh-CN-XiaoxiaoNeural") -> None:
        self._voice = voice
        self._edge_available = self._check_edge_tts()

    def _check_edge_tts(self) -> bool:
        try:
            import edge_tts  # noqa: F401

            return True
        except ImportError:
            return False

    async def convert(self, text: str) -> bytes | None:
        """Convert text to WAV audio bytes.

        Returns:
            WAV bytes on success, None on failure.
        """
        if not text.strip():
            return None

        if self._edge_available:
            return await self._edge_speak(text)

        # Fallback: OS-native TTS → write temp file → read back
        logger.info("edge-tts unavailable, trying OS-native TTS")
        return await self._os_native_speak(text)

    async def _edge_speak(self, text: str) -> bytes | None:
        try:
            import edge_tts

            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
                tmp = f.name
            communicate = edge_tts.Communicate(text, self._voice)
            await communicate.save(tmp)
            with open(tmp, "rb") as f:
                audio = f.read()
            os.unlink(tmp)
            return audio
        except Exception as e:
            logger.warning("edge-tts failed: %s", e)
            return None

    async def _os_native_speak(self, text: str) -> bytes | None:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as _tf:
            tmp_wav = Path(_tf.name)
        try:
            if os.name == "nt":
                # Windows SAPI via PowerShell
                script = f'''
                Add-Type -AssemblyName System.Speech
                $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
                $synth.SetOutputToWaveFile("{tmp_wav}")
                $synth.Speak("{text}")
                $synth.Dispose()
                '''
                subprocess.run(
                    ["powershell", "-Command", script],
                    capture_output=True,
                    timeout=30,
                )
            elif platform.system() == "Darwin":
                # macOS: say -o
                subprocess.run(
                    ["say", "-o", str(tmp_wav), text],
                    capture_output=True,
                    timeout=30,
                )
            else:
                # Linux: espeak → wav
                subprocess.run(
                    ["espeak", "-w", str(tmp_wav), text],
                    capture_output=True,
                    timeout=30,
                )

            if tmp_wav.exists() and tmp_wav.stat().st_size > 0:
                audio = tmp_wav.read_bytes()
                tmp_wav.unlink()
                return audio
        except Exception as e:
            logger.warning("OS-native TTS failed: %s", e)
        finally:
            if tmp_wav.exists():
                tmp_wav.unlink()
        return None


class STT:
    """Speech-to-text transcriber.  Uses whisper or speech_recognition."""

    def __init__(self, model: str = "base") -> None:
        self._model = model
        self._whisper_available = self._check_whisper()

    def _check_whisper(self) -> bool:
        try:
            import whisper  # noqa: F401

            return True
        except ImportError:
            return False

    async def transcribe(self, audio_bytes: bytes | str) -> str:
        """Transcribe audio to text.

        Args:
            audio_bytes: Raw WAV/MP3 bytes, or a file path string.

        Returns:
            Transcribed text, or empty string on failure.
        """
        if not audio_bytes:
            return ""

        # If string, treat as file path
        if isinstance(audio_bytes, str):
            path = audio_bytes
        else:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as _tf:
                _tf.write(audio_bytes)
                tmp = Path(_tf.name)
            path = str(tmp)

        try:
            if self._whisper_available:
                return await self._whisper_transcribe(path)
            return await self._sr_transcribe(path)
        except Exception as e:
            logger.warning("STT failed: %s", e)
            return ""
        finally:
            if isinstance(audio_bytes, bytes) and Path(path).exists():
                try:
                    os.unlink(path)
                except OSError:
                    logger.debug("Speech: could not unlink temp audio file", exc_info=True)

    async def _whisper_transcribe(self, path: str) -> str:
        import whisper

        model = whisper.load_model(self._model)
        result = model.transcribe(path, language="zh")
        return result.get("text", "").strip()

    async def _sr_transcribe(self, path: str) -> str:
        try:
            import speech_recognition as sr
        except ImportError:
            logger.warning("speech_recognition not installed — STT unavailable")
            return ""

        r = sr.Recognizer()
        with sr.AudioFile(path) as source:
            audio = r.record(source)
        try:
            return r.recognize_google(audio, language="zh-CN")
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as e:
            logger.warning("STT API error: %s", e)
            return ""


# ── Simple sync wrapper for CLI / quick testing ──────────────────────────


def speak(text: str, voice: str = "zh-CN-XiaoxiaoNeural") -> bytes | None:
    """Synchronous TTS — save audio to temp file, return path."""
    import asyncio

    tts = TTS(voice=voice)
    return asyncio.run(tts.convert(text))


def listen(file_path: str) -> str:
    """Synchronous STT — transcribe an audio file to text."""
    import asyncio

    stt = STT()
    return asyncio.run(stt.transcribe(file_path))
