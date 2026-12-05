import logging
from dataclasses import dataclass

from prism.asr.streaming import Transcriber, VoiceDetector
from prism.config import Settings
from prism.summary.extractive import TextRankSummarizer
from prism.summary.llm import OllamaSummarizer
from prism.summary.service import SummaryService
from prism.translate import Translator

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Engines:
    transcriber: Transcriber
    vad: VoiceDetector
    summaries: SummaryService | None
    translator: Translator | None


def build_engines(settings: Settings, summaries_enabled: bool = True) -> Engines:
    from prism.asr.whisper import SileroDetector, WhisperTranscriber

    transcriber = WhisperTranscriber(settings.asr_model, settings.asr_compute_type)
    summaries = None
    if summaries_enabled:
        llm = OllamaSummarizer(settings.ollama_model, settings.ollama_host)
        if not llm.available():
            log.warning(
                "Ollama model %s is not reachable at %s; using basic summaries",
                settings.ollama_model,
                settings.ollama_host,
            )
            llm = None
        summaries = SummaryService(llm, TextRankSummarizer())
    return Engines(transcriber, SileroDetector(), summaries, translator=None)
