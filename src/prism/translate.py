import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Protocol

SUPPORTED = {"kan_Knda": "Kannada", "hin_Deva": "Hindi"}
SOURCE_LANGUAGE = "eng_Latn"
END_OF_SENTENCE = "</s>"
TOKENIZER_FILE = "sentencepiece.bpe.model"


class Translator(Protocol):
    def translate(self, texts: list[str], target: str) -> list[str]: ...


class NllbTranslator:
    """English to Indian-language translation with a CTranslate2 build of NLLB-200."""

    def __init__(self, model: Any, tokenizer: Any, cache_size: int = 1024) -> None:
        self._model = model
        self._tokenizer = tokenizer
        self._cache: OrderedDict[tuple[str, str], str] = OrderedDict()
        self._cache_size = cache_size
        self._lock = threading.Lock()

    @classmethod
    def load(cls, model_dir: Path, threads: int = 2) -> "NllbTranslator":
        import ctranslate2
        import sentencepiece

        tokenizer_path = model_dir / TOKENIZER_FILE
        if not tokenizer_path.is_file():
            raise FileNotFoundError(f"{tokenizer_path} is missing; run scripts/convert_nllb.sh")
        model = ctranslate2.Translator(str(model_dir), device="cpu", inter_threads=threads)
        tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(tokenizer_path))
        return cls(model, tokenizer)

    def translate(self, texts: list[str], target: str) -> list[str]:
        if target not in SUPPORTED:
            raise ValueError(f"Unsupported language {target}")
        results = {i: text for i, text in enumerate(texts) if not text.strip()}
        with self._lock:
            for i, text in enumerate(texts):
                if i not in results and (text, target) in self._cache:
                    self._cache.move_to_end((text, target))
                    results[i] = self._cache[(text, target)]
        missing = [i for i in range(len(texts)) if i not in results]
        if missing:
            translated = self._run([texts[i] for i in missing], target)
            with self._lock:
                for i, text in zip(missing, translated, strict=True):
                    results[i] = text
                    self._remember((texts[i], target), text)
        return [results[i] for i in range(len(texts))]

    def _run(self, texts: list[str], target: str) -> list[str]:
        source = [
            [SOURCE_LANGUAGE, *self._tokenizer.encode(text, out_type=str), END_OF_SENTENCE]
            for text in texts
        ]
        outputs = self._model.translate_batch(
            source, target_prefix=[[target]] * len(texts), beam_size=2, max_decoding_length=256
        )
        return [self._tokenizer.decode(output.hypotheses[0][1:]) for output in outputs]

    def _remember(self, key: tuple[str, str], value: str) -> None:
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
