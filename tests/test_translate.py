import dataclasses
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from prism.app import create_app
from prism.config import Settings
from prism.engines import load_translator
from prism.translate import NllbTranslator
from tests.conftest import LOCAL


class WordTokenizer:
    def encode(self, text: str, out_type=str) -> list[str]:
        return text.split()

    def decode(self, tokens: list[str]) -> str:
        return " ".join(tokens)


class UppercaseModel:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def translate_batch(self, source, target_prefix, **options):
        self.calls.append({"source": source, "target_prefix": target_prefix})
        return [
            SimpleNamespace(hypotheses=[[prefix[0], *(t.upper() for t in tokens[1:-1])]])
            for tokens, prefix in zip(source, target_prefix, strict=True)
        ]


class SlowModel:
    def __init__(self, inner: UppercaseModel) -> None:
        self.inner = inner

    def translate_batch(self, source, target_prefix, **options):
        time.sleep(0.2)
        return self.inner.translate_batch(source, target_prefix, **options)


class FailingOnceModel:
    def __init__(self, inner: UppercaseModel) -> None:
        self.inner = inner
        self.failed = False

    def translate_batch(self, source, target_prefix, **options):
        if not self.failed:
            self.failed = True
            raise RuntimeError("model crashed")
        return self.inner.translate_batch(source, target_prefix, **options)


@pytest.fixture
def model():
    return UppercaseModel()


@pytest.fixture
def translator(model):
    return NllbTranslator(model, WordTokenizer())


def test_marks_source_as_english_and_asks_for_the_target_language(translator, model):
    assert translator.translate(["plants make food"], "kan_Knda") == ["PLANTS MAKE FOOD"]

    call = model.calls[0]
    assert call["source"] == [["eng_Latn", "plants", "make", "food", "</s>"]]
    assert call["target_prefix"] == [["kan_Knda"]]


def test_rejects_languages_it_was_not_set_up_for(translator):
    with pytest.raises(ValueError, match="fra_Latn"):
        translator.translate(["hello"], "fra_Latn")


def test_repeated_text_is_served_from_cache(translator, model):
    translator.translate(["inside the leaf"], "hin_Deva")
    assert translator.translate(["inside the leaf", "oxygen"], "hin_Deva") == [
        "INSIDE THE LEAF",
        "OXYGEN",
    ]

    assert [call["source"] for call in model.calls] == [
        [["eng_Latn", "inside", "the", "leaf", "</s>"]],
        [["eng_Latn", "oxygen", "</s>"]],
    ]


def test_students_asking_at_once_share_one_translation(model):
    slow = SlowModel(model)
    translator = NllbTranslator(slow, WordTokenizer())

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: translator.translate(["oxygen"], "kan_Knda"), range(8)))

    assert results == [["OXYGEN"]] * 8
    assert len(model.calls) == 1


def test_a_failed_translation_is_not_remembered(model):
    broken = FailingOnceModel(model)
    translator = NllbTranslator(broken, WordTokenizer())

    with pytest.raises(RuntimeError):
        translator.translate(["oxygen"], "kan_Knda")

    assert translator.translate(["oxygen"], "kan_Knda") == ["OXYGEN"]


def test_cache_is_per_language(translator, model):
    translator.translate(["oxygen"], "hin_Deva")
    translator.translate(["oxygen"], "kan_Knda")

    assert len(model.calls) == 2


def test_blank_text_never_reaches_the_model(translator, model):
    assert translator.translate(["", "  "], "hin_Deva") == ["", "  "]
    assert model.calls == []


def test_cache_forgets_oldest_entries_beyond_its_size(model):
    translator = NllbTranslator(model, WordTokenizer(), cache_size=2)
    for word in ["one", "two", "three", "one"]:
        translator.translate([word], "hin_Deva")

    assert len(model.calls) == 4


def test_api_translates_with_installed_model(settings, engines, translator):
    app = create_app(settings, dataclasses.replace(engines, translator=translator))
    with TestClient(app, client=LOCAL) as client:
        ok = client.post("/api/translate", json={"text": "hello class", "target": "hin_Deva"})
        bad = client.post("/api/translate", json={"text": "hello", "target": "fra_Latn"})
        health = client.get("/api/health").json()

    assert ok.json() == {"text": "HELLO CLASS"}
    assert bad.status_code == 400
    assert health["translation"] is True


def test_translation_is_off_when_no_model_is_installed(tmp_path):
    assert load_translator(Settings(data_dir=tmp_path)) is None


def test_translation_reports_a_broken_model_folder_instead_of_crashing(tmp_path, caplog):
    model_dir = tmp_path / "nllb"
    model_dir.mkdir()

    assert load_translator(Settings(data_dir=tmp_path, nllb_dir=model_dir)) is None
    assert "Translation is off" in caplog.text


class TruncatingModel(UppercaseModel):
    def translate_batch(self, source, target_prefix, **options):
        limit = options["max_decoding_length"]
        results = super().translate_batch(source, target_prefix, **options)
        for result in results:
            result.hypotheses[0] = result.hypotheses[0][:limit]
        return results


def test_long_text_is_translated_sentence_by_sentence_without_losing_the_end():
    model = TruncatingModel()
    translator = NllbTranslator(model, WordTokenizer())
    sentences = [" ".join(["leaf"] * 150) + ".", " ".join(["root"] * 150) + "."]

    (translated,) = translator.translate([" ".join(sentences)], "kan_Knda")

    assert translated == " ".join(s.upper() for s in sentences)
    assert len(model.calls[0]["source"]) == 2


def test_one_very_long_sentence_is_not_cut_short():
    translator = NllbTranslator(TruncatingModel(), WordTokenizer())
    sentence = " ".join(["stomata"] * 400)

    assert translator.translate([sentence], "hin_Deva") == [sentence.upper()]
