import logging
from dataclasses import dataclass

from prism.asr.streaming import Transcriber, VoiceDetector
from prism.config import Settings
from prism.summary.extractive import TextRankSummarizer
from prism.summary.llm import OllamaSummarizer
from prism.summary.service import SummaryService
from prism.translate import NllbTranslator, Translator

log = logging.getLogger(__name__)

NLLB_FOLDER = "nllb-600m-int8"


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
    return Engines(transcriber, SileroDetector(), summaries, load_translator(settings))


def load_translator(settings: Settings) -> Translator | None:
    model_dir = settings.nllb_dir or settings.data_dir / "models" / NLLB_FOLDER
    if settings.nllb_dir is None and not model_dir.is_dir():
        return None
    try:
        return NllbTranslator.load(model_dir)
    except (ImportError, OSError, RuntimeError) as error:
        log.warning("Translation is off: could not load NLLB from %s (%s)", model_dir, error)
        return None
