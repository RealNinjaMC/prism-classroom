import io
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from prism.app import create_app
from prism.config import Settings
from prism.engines import Engines
from prism.summary.extractive import TextRankSummarizer
from prism.summary.service import SummaryService
from tests.fakes import SAMPLE_RATE, EnergyVad, ScriptedTranscriber

LOCAL = ("127.0.0.1", 50000)
REMOTE = ("10.0.0.5", 5000)


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path, summary_every_words=10_000)


@pytest.fixture
def engines():
    return Engines(
        transcriber=ScriptedTranscriber(),
        vad=EnergyVad(),
        summaries=SummaryService(None, TextRankSummarizer()),
        translator=None,
    )


@pytest.fixture
def app(settings, engines):
    return create_app(settings, engines)


@pytest.fixture
def client(app):
    with TestClient(app, client=LOCAL) as test_client:
        yield test_client


@pytest.fixture
def remote_client(app):
    with TestClient(app, client=REMOTE) as test_client:
        yield test_client


def wav_bytes(audio: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes((audio * 32767).astype("<i2").tobytes())
    return buffer.getvalue()
