from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel, decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

SAMPLE_RATE = 16_000


class WhisperTranscriber:
    def __init__(self, model: str, compute_type: str = "int8") -> None:
        try:
            self._model = WhisperModel(
                model, device="cpu", compute_type=compute_type, local_files_only=True
            )
        except FileNotFoundError:
            self._model = WhisperModel(model, device="cpu", compute_type=compute_type)
        self._language = "en" if model.endswith(".en") else None

    def transcribe(self, audio: np.ndarray, prompt: str | None) -> str:
        segments, _ = self._model.transcribe(
            audio,
            language=self._language,
            beam_size=1,
            condition_on_previous_text=False,
            initial_prompt=prompt,
            vad_filter=False,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()


class SileroDetector:
    def __init__(self, threshold: float = 0.5) -> None:
        self._options = VadOptions(
            threshold=threshold, min_silence_duration_ms=150, speech_pad_ms=100
        )

    def speech_spans(self, audio: np.ndarray) -> list[tuple[int, int]]:
        if len(audio) == 0:
            return []
        stamps = get_speech_timestamps(audio, self._options, sampling_rate=SAMPLE_RATE)
        return [(stamp["start"], stamp["end"]) for stamp in stamps]


def decode_audio_file(path: Path) -> np.ndarray:
    return decode_audio(str(path), sampling_rate=SAMPLE_RATE)
