from pathlib import Path

import pytest

from prism.config import load_settings


def test_load_settings_uses_defaults_when_env_empty():
    settings = load_settings({})
    assert settings.port == 8000
    assert settings.asr_model == "small.en"
    assert settings.ollama_model == "qwen2.5:3b"
    assert settings.summary_every_words == 250
    assert settings.data_dir == Path.home() / ".prism"


def test_load_settings_reads_env():
    settings = load_settings({"PRISM_PORT": "9001", "PRISM_ASR_MODEL": "base.en"})
    assert settings.port == 9001
    assert settings.asr_model == "base.en"


def test_load_settings_rejects_bad_port():
    with pytest.raises(ValueError, match="PRISM_PORT"):
        load_settings({"PRISM_PORT": "abc"})
