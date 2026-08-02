"""Configuration loader for GleanChwah.

Reads environment variables and provides typed configuration objects
for all major subsystems: LLM, memory, desktop, and learning loop.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from gleanchwah.security.secrets import redact

logger = logging.getLogger(__name__)


# ── Sub-configurations ────────────────────────────────────────────────────


@dataclass
class LLMConfig:
    """LLM provider configuration."""

    provider: str = "deepseek"
    base_url: str = "https://api.deepseek.com"
    api_key: str = ""
    model: str = "deepseek-v4-flash"
    max_tokens: int = 4096
    temperature: float = 0.7


@dataclass
class MemoryConfig:
    """Memory subsystem configuration."""

    backend: str = "sqlite"
    path: str = "~/.gleanchwah/data/memory.db"


@dataclass
class DesktopConfig:
    """Desktop application configuration."""

    port: int = 5173
    api_port: int = 8765


@dataclass
class LearningConfig:
    """Learning loop configuration."""

    enabled: bool = True
    min_confidence: float = 0.6
    max_signals_per_session: int = 10


@dataclass
class GleanChwahConfig:
    """Top-level GleanChwah configuration."""

    llm: LLMConfig = field(default_factory=LLMConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    desktop: DesktopConfig = field(default_factory=DesktopConfig)
    learning: LearningConfig = field(default_factory=LearningConfig)

    @classmethod
    def from_env(cls, env_file: str | None = None) -> GleanChwahConfig:
        """Load configuration from environment variables.

        Reads a .env file if *env_file* is provided or if one exists
        in the default locations (cwd, home), then populates fields
        from ``GLEANCHWAH_*`` prefixed environment variables.

        Args:
            env_file: Optional explicit path to a .env file.

        Returns:
            A fully populated ``GleanChwahConfig`` instance.
        """
        if env_file:
            load_dotenv(env_file)
        else:
            load_dotenv()

        return cls(
            llm=LLMConfig(
                provider=_env_str("GLEANCHWAH_LLM_PROVIDER", "deepseek"),
                base_url=_env_str("GLEANCHWAH_LLM_BASE_URL", "https://api.deepseek.com"),
                api_key=_env_str("GLEANCHWAH_LLM_API_KEY", ""),
                model=_env_str("GLEANCHWAH_LLM_MODEL", "deepseek-v4-flash"),
                max_tokens=_env_int("GLEANCHWAH_LLM_MAX_TOKENS", 4096),
                temperature=_env_float("GLEANCHWAH_LLM_TEMPERATURE", 0.7),
            ),
            memory=MemoryConfig(
                backend=_env_str("GLEANCHWAH_MEMORY_BACKEND", "sqlite"),
                path=_env_str("GLEANCHWAH_MEMORY_PATH", "~/.gleanchwah/data/memory.db"),
            ),
            desktop=DesktopConfig(
                port=_env_int("GLEANCHWAH_DESKTOP_PORT", 5173),
                api_port=int(
                    _env_get(
                        "GLEANCHWAH_API_PORT",
                        _env_get("GLEANCHWAH_DESKTOP_API_PORT", "8765"),
                    )
                ),
            ),
            learning=LearningConfig(
                enabled=_env_bool("GLEANCHWAH_LEARNING_ENABLED", True),
                min_confidence=_env_float("GLEANCHWAH_LEARNING_MIN_CONFIDENCE", 0.6),
                max_signals_per_session=_env_int("GLEANCHWAH_LEARNING_MAX_SIGNALS", 10),
            ),
        )

    @classmethod
    def from_json(cls, json_path: str | Path | None = None) -> GleanChwahConfig | None:
        """Load configuration from a JSON file.

        Args:
            json_path: Path to config.json. Defaults to ``~/.gleanchwah/config.json``.

        Returns:
            A ``GleanChwahConfig`` instance, or ``None`` if the file doesn't exist.
        """
        if json_path is None:
            json_path = Path.home() / ".gleanchwah" / "config.json"
        p = Path(json_path).expanduser()
        if not p.is_file():
            return None
        raw = p.read_text("utf-8").strip()
        if not raw:
            return None  # empty file → treat as not configured
        try:
            import json

            data = json.loads(raw)
            llm = data.get("llm", {})
            mem = data.get("memory", {})
            desk = data.get("desktop", {})
            learn = data.get("learning", {})
            return cls(
                llm=LLMConfig(
                    provider=llm.get("provider", "deepseek"),
                    base_url=llm.get("base_url", "https://api.deepseek.com"),
                    api_key=llm.get("api_key", ""),
                    model=llm.get("model", "deepseek-v4-flash"),
                    max_tokens=llm.get("max_tokens", 4096),
                    temperature=llm.get("temperature", 0.7),
                ),
                memory=MemoryConfig(
                    backend=mem.get("backend", "sqlite"),
                    path=mem.get("path", "~/.gleanchwah/data/memory.db"),
                ),
                desktop=DesktopConfig(
                    port=desk.get("port", 5173),
                    api_port=desk.get("api_port", 8765),
                ),
                learning=LearningConfig(
                    enabled=learn.get("enabled", True),
                    min_confidence=learn.get("min_confidence", 0.6),
                    max_signals_per_session=learn.get("max_signals", 10),
                ),
            )
        except Exception as e:
            logger.warning("Failed to load config.json: %s", e)
            return None

    def save(self, json_path: str | Path | None = None) -> None:
        """Save configuration to a JSON file.

        Args:
            json_path: Path to config.json. Defaults to ``~/.gleanchwah/config.json``.
        """
        if json_path is None:
            json_path = Path.home() / ".gleanchwah" / "config.json"
        p = Path(json_path).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        import json

        data = {
            "llm": {
                "provider": self.llm.provider,
                "base_url": self.llm.base_url,
                "api_key": self.llm.api_key,
                "model": self.llm.model,
                "max_tokens": self.llm.max_tokens,
                "temperature": self.llm.temperature,
            },
            "memory": {
                "backend": self.memory.backend,
                "path": self.memory.path,
            },
            "desktop": {
                "port": self.desktop.port,
                "api_port": self.desktop.api_port,
            },
            "learning": {
                "enabled": self.learning.enabled,
                "min_confidence": self.learning.min_confidence,
                "max_signals_per_session": self.learning.max_signals_per_session,
            },
        }
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")
        logger.debug("Saved config to %s (llm.api_key=%s)", p, redact(self.llm.api_key))

    def resolve_llm_api_key(self, env_var: str = "GLEANCHWAH_LLM_API_KEY") -> str | None:
        """Resolve the LLM API key, preferring the environment over plaintext.

        Returns the env value when set; otherwise the in-memory plaintext
        (which ``save`` no longer persists).  See §5.7 secret management.
        """
        from gleanchwah.security.secrets import resolve_secret

        return resolve_secret(
            "llm_api_key",
            env_var=env_var,
            plaintext=self.llm.api_key,
        ).value

    def ensure_paths(self) -> None:
        """Create all necessary data directories under ~/.gleanchwah/."""
        base = Path.home() / ".gleanchwah"
        for subdir in ["data", "memories", "documents", "logs", "plugins", "skills/crystallized"]:
            (base / subdir).mkdir(parents=True, exist_ok=True)
        memory_path = Path(self.memory.path).expanduser()
        memory_path.parent.mkdir(parents=True, exist_ok=True)
        logger.debug("Ensured .gleanchwah directories under %s", base)


# ── Environment helpers ───────────────────────────────────────────────────


def _env_get(key: str, default: str) -> str:
    """Read an env var, supporting both ``GLEANCHWAH_*`` and short names.

    A ``GLEANCHWAH_LLM_MODEL`` lookup also falls back to the bare ``LLM_MODEL``,
    keeping every config key consistent regardless of which form is used.
    """
    val = os.environ.get(key)
    if val is None and key.startswith("GLEANCHWAH_"):
        short = key[11:]
        val = os.environ.get(short)
    return val if val is not None else default


def _env_str(key: str, default: str) -> str:
    return _env_get(key, default)


def load_config(env_file: str | None = None) -> dict:
    """Load configuration from environment + JSON (JSON takes priority).

    Returns:
        A dict with keys: llm, memory, desktop, learning.
    """
    # Start with env defaults
    cfg = GleanChwahConfig.from_env(env_file)

    # Override with saved JSON if it exists
    saved = GleanChwahConfig.from_json()
    if saved is not None:
        cfg = saved
        logger.debug("Loaded config from ~/.gleanchwah/config.json")

    cfg.ensure_paths()
    return {
        "llm": {
            "provider": cfg.llm.provider,
            "base_url": cfg.llm.base_url,
            "api_key": cfg.llm.api_key,
            "model": cfg.llm.model,
            "max_tokens": cfg.llm.max_tokens,
            "temperature": cfg.llm.temperature,
        },
        "memory": {
            "backend": cfg.memory.backend,
            "path": cfg.memory.path,
        },
        "desktop": {
            "port": cfg.desktop.port,
            "api_port": cfg.desktop.api_port,
        },
        "learning": {
            "enabled": cfg.learning.enabled,
            "min_confidence": cfg.learning.min_confidence,
            "max_signals_per_session": cfg.learning.max_signals_per_session,
        },
    }


def save_config(config_dict: dict) -> None:
    """Save a config dict to ~/.gleanchwah/config.json.

    Args:
        config_dict: Dict with keys: llm, memory, desktop, learning.
    """
    # Load the on-disk config as base so partial updates never wipe existing fields.
    cfg = GleanChwahConfig.from_json()
    if cfg is None:
        cfg = GleanChwahConfig.from_env()

    llm = config_dict.get("llm", {})
    cfg.llm.provider = llm.get("provider", cfg.llm.provider)
    cfg.llm.base_url = llm.get("base_url", cfg.llm.base_url)
    cfg.llm.api_key = llm.get("api_key", cfg.llm.api_key)
    cfg.llm.model = llm.get("model", cfg.llm.model)
    cfg.llm.max_tokens = llm.get("max_tokens") or cfg.llm.max_tokens
    cfg.llm.temperature = llm.get("temperature", cfg.llm.temperature)

    mem = config_dict.get("memory", {})
    cfg.memory.backend = mem.get("backend", cfg.memory.backend)
    cfg.memory.path = mem.get("path", cfg.memory.path)

    desk = config_dict.get("desktop", {})
    cfg.desktop.port = desk.get("port", cfg.desktop.port)
    cfg.desktop.api_port = desk.get("api_port", cfg.desktop.api_port)

    learn = config_dict.get("learning", {})
    cfg.learning.enabled = learn.get("enabled", cfg.learning.enabled)
    cfg.learning.min_confidence = learn.get("min_confidence", cfg.learning.min_confidence)
    cfg.learning.max_signals_per_session = learn.get(
        "max_signals_per_session", cfg.learning.max_signals_per_session
    )

    cfg.save()


def _env_int(key: str, default: int) -> int:
    val = _env_get(key, "")
    if val == "":
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def _env_float(key: str, default: float) -> float:
    val = _env_get(key, "")
    if val == "":
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _env_bool(key: str, default: bool) -> bool:
    val = _env_get(key, "")
    if val == "":
        return default
    return val.lower() in ("1", "true", "yes", "on")
