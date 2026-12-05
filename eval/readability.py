"""How much easier to read are Prism's summaries than the lecture itself?

Scores each sample lecture and its summaries with the Flesch-Kincaid grade level (the US
school grade a reader needs) and Flesch reading ease (0-100, higher is easier). The LLM
summary runs through the same OllamaSummarizer the app uses, so Ollama must be running.
"""

import argparse
import time

import textstat
from common import lectures, write_csv

from prism.summary.extractive import TextRankSummarizer
from prism.summary.llm import OllamaSummarizer


def score(lecture: str, version: str, text: str, seconds: float | None = None) -> dict:
    return {
        "lecture": lecture,
        "version": version,
        "words": textstat.lexicon_count(text),
        "fk_grade": round(textstat.flesch_kincaid_grade(text), 1),
        "reading_ease": round(textstat.flesch_reading_ease(text), 1),
        "seconds": round(seconds, 1) if seconds is not None else "",
        "text": text,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen2.5:3b", help="Ollama model")
    args = parser.parse_args()

    llm = OllamaSummarizer(args.model)
    if not llm.available():
        raise SystemExit(f"Ollama is not serving {args.model}. Run: ollama pull {args.model}")
    textrank = TextRankSummarizer()

    rows = []
    for name, text in lectures():
        rows.append(score(name, "transcript", text))
        started = time.perf_counter()
        summary = llm.update(None, text)
        elapsed = time.perf_counter() - started
        rows.append(score(name, "llm_simple", summary.simple, elapsed))
        rows.append(score(name, "llm_standard", summary.standard))
        rows.append(score(name, "textrank", textrank.summarise(text).simple))
        for row in rows[-4:]:
            print({k: v for k, v in row.items() if k != "text"})

    path = write_csv(f"readability_{args.model.replace(':', '-')}.csv", rows)
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
