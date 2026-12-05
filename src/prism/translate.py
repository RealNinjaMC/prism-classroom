import re
import threading
from collections import OrderedDict
from concurrent.futures import Future
from pathlib import Path
from typing import Any, Protocol

SUPPORTED = {"kan_Knda": "Kannada", "hin_Deva": "Hindi"}
SOURCE_LANGUAGE = "eng_Latn"
END_OF_SENTENCE = "</s>"
TOKENIZER_FILE = "sentencepiece.bpe.model"
MIN_DECODING_LENGTH = 256
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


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
        self._in_flight: dict[tuple[str, str], Future[str]] = {}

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
        split = [SENTENCE_END.split(text.strip()) if text.strip() else [text] for text in texts]
        pieces = self._translate_sentences([p for sentences in split for p in sentences], target)
        joined: list[str] = []
        for sentences in split:
            joined.append(" ".join(pieces[: len(sentences)]))
            pieces = pieces[len(sentences) :]
        return joined

    def _translate_sentences(self, texts: list[str], target: str) -> list[str]:
        results = {i: text for i, text in enumerate(texts) if not text.strip()}
        mine: dict[tuple[str, str], Future[str]] = {}
        waiting: dict[int, Future[str]] = {}
        with self._lock:
            for i, text in enumerate(texts):
                key = (text, target)
                if i in results:
                    continue
                if key in self._cache:
                    self._cache.move_to_end(key)
                    results[i] = self._cache[key]
                elif key in self._in_flight:
                    waiting[i] = self._in_flight[key]
                else:
                    mine[key] = self._in_flight[key] = Future()
                    waiting[i] = mine[key]
        if mine:
            self._translate_owned(mine, target)
        for i, pending in waiting.items():
            results[i] = pending.result()
        return [results[i] for i in range(len(texts))]

    def _translate_owned(self, owned: dict[tuple[str, str], Future[str]], target: str) -> None:
        keys = list(owned)
        try:
            translated = self._run([text for text, _ in keys], target)
        except BaseException as error:
            with self._lock:
                for key in keys:
                    del self._in_flight[key]
            for pending in owned.values():
                pending.set_exception(error)
            raise
        with self._lock:
            for key, text in zip(keys, translated, strict=True):
                self._remember(key, text)
                del self._in_flight[key]
        for key, text in zip(keys, translated, strict=True):
            owned[key].set_result(text)

    def _run(self, texts: list[str], target: str) -> list[str]:
        source = [
            [SOURCE_LANGUAGE, *self._tokenizer.encode(text, out_type=str), END_OF_SENTENCE]
            for text in texts
        ]
        longest = max(len(tokens) for tokens in source)
        outputs = self._model.translate_batch(
            source,
            target_prefix=[[target]] * len(texts),
            beam_size=2,
            max_decoding_length=max(MIN_DECODING_LENGTH, 2 * longest),
        )
        return [self._tokenizer.decode(output.hypotheses[0][1:]) for output in outputs]

    def _remember(self, key: tuple[str, str], value: str) -> None:
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
