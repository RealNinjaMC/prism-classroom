import shutil
import subprocess
import sys

import numpy as np
import pytest

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        sys.platform != "darwin" or shutil.which("say") is None,
        reason="needs the macOS 'say' command to synthesise speech",
    ),
]

SENTENCE = "Photosynthesis converts light energy into chemical energy."


@pytest.fixture(scope="module")
def spoken_sentence(tmp_path_factory):
    from prism.asr.whisper import decode_audio_file

    path = tmp_path_factory.mktemp("speech") / "sentence.aiff"
    subprocess.run(["say", "-o", str(path), SENTENCE], check=True)
    return decode_audio_file(path)


def test_whisper_transcribes_synthetic_speech(spoken_sentence):
    from prism.asr.whisper import WhisperTranscriber

    text = WhisperTranscriber("base.en").transcribe(spoken_sentence, prompt=None)

    assert "photosynthesis" in text.lower()


def test_silero_finds_speech_but_not_silence(spoken_sentence):
    from prism.asr.whisper import SileroDetector

    detector = SileroDetector()

    assert detector.speech_spans(spoken_sentence)
    assert detector.speech_spans(np.zeros(16_000, dtype=np.float32)) == []
