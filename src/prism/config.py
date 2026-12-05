import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

PREFIX = "PRISM_"


@dataclass(frozen=True)
class Settings:
    host: str = "0.0.0.0"
    port: int = 8000
    data_dir: Path = field(default_factory=lambda: Path.home() / ".prism")
    asr_model: str = "small.en"
    asr_compute_type: str = "int8"
    ollama_host: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    summary_every_words: int = 250
    nllb_dir: Path | None = None
    max_upload_mb: int = 200

    @property
    def database_path(self) -> Path:
        return self.data_dir / "prism.db"


def _parse_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(PREFIX + name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"{PREFIX}{name} must be an integer, got {raw!r}") from None


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    defaults = Settings()

    def text(name: str, default: str) -> str:
        return env.get(PREFIX + name, default)

    nllb = env.get(PREFIX + "NLLB_DIR")
    return Settings(
        host=text("HOST", defaults.host),
        port=_parse_int(env, "PORT", defaults.port),
        data_dir=Path(text("DATA_DIR", str(defaults.data_dir))).expanduser(),
        asr_model=text("ASR_MODEL", defaults.asr_model),
        asr_compute_type=text("ASR_COMPUTE_TYPE", defaults.asr_compute_type),
        ollama_host=text("OLLAMA_HOST", defaults.ollama_host),
        ollama_model=text("OLLAMA_MODEL", defaults.ollama_model),
        summary_every_words=_parse_int(env, "SUMMARY_EVERY_WORDS", defaults.summary_every_words),
        nllb_dir=Path(nllb).expanduser() if nllb else None,
        max_upload_mb=_parse_int(env, "MAX_UPLOAD_MB", defaults.max_upload_mb),
    )
