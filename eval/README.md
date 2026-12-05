# Evaluation

Three questions decide whether Prism helps in a real classroom:

1. **Are the captions right?** Word error rate (WER) on a standard benchmark.
2. **Do they keep up with the teacher?** Caption lag while streaming a lecture.
3. **Are the summaries easier to read than the lecture?** Readability grade.

All numbers below were measured on a MacBook Air (Apple M5, 16 GB) on the CPU only,
which is the kind of laptop a teacher would bring to class. Every script writes its raw,
per-item results to [`results/`](results/), so the tables can be checked line by line.

```bash
uv sync --group eval
uv run --group eval python eval/wer.py --model small.en      # needs LibriSpeech, see below
uv run --group eval python eval/latency.py --model small.en  # macOS: lectures are read by `say`
uv run --group eval python eval/readability.py               # needs Ollama with qwen2.5:3b
```

## 1. Caption accuracy

100 utterances spread evenly across all 40 speakers of
[LibriSpeech](https://www.openslr.org/12) test-clean (13.3 minutes of audio). Text is
lowercased and stripped of punctuation before scoring.

| Whisper model | WER | Real-time factor |
| --- | ---: | ---: |
| `base.en` | 5.3% | 0.05 |
| `small.en` (default) | **3.6%** | 0.16 |

A real-time factor of 0.16 means one minute of speech takes about ten seconds to
transcribe. `small.en` makes a third fewer errors than `base.en`, which is why it is the
default; `base.en` is the choice for older laptops (`PRISM_ASR_MODEL=base.en`).

Download the test set once (346 MB):

```bash
curl -L https://openslr.magicdatatech.com/resources/12/test-clean.tar.gz | tar xz -C eval/data
```

## 2. Live latency

Each lecture in [`lectures/`](lectures/) is synthesised with the macOS voice *Rishi*
(Indian English) and streamed through the same `StreamingTranscriber` the app uses. Audio
arrives in 100 ms chunks on a simulated clock: nothing is processed before it has been
spoken, and processing time pushes the clock forward, exactly as in `AsrWorker`.

| Model | Caption lag, median | Caption lag, p90 | Sentence end to final caption, median | WER |
| --- | ---: | ---: | ---: | ---: |
| `base.en` | 0.5 s | 4.6 s | 8.7 s | 2.1% |
| `small.en` | 1.6 s | 6.8 s | 9.4 s | 1.8% |

Each figure is the median over the three lectures; WER is their mean.

*Caption lag* is how far the newest words on a student's screen trail the teacher. Students
read the grey in-progress line, which updates about once a second; the final caption then
replaces it with a corrected version. Finals are slow on these recordings because the
synthetic voice rarely pauses for the 0.6 s Prism waits for, so many sentences are only
closed by the 15 s limit. Human teachers pause more often.

This test found a real bug: Whisper takes 0.9 to 1.6 s per check on this laptop, longer
than the 1 s between checks, so audio queued up and captions drifted further behind as
the lecture went on: by the end of an 80-second lecture, final captions were almost a
minute late. The worker now merges audio that arrived
while it was busy into a single step, and the lag stays flat.

## 3. Summary readability

[Flesch-Kincaid grade](https://en.wikipedia.org/wiki/Flesch%E2%80%93Kincaid_readability_tests)
(the US school grade needed to follow a text; lower is easier) and Flesch reading ease
(0 to 100; higher is easier), averaged over the three lectures.

| Text | FK grade | Reading ease | Words |
| --- | ---: | ---: | ---: |
| Lecture transcript | 8.1 | 66.2 | 214 |
| LLM summary, *simple* | **3.4** | **87.2** | 63 |
| LLM summary, *standard* | 7.5 | 64.3 | 131 |
| Basic mode (TextRank, no LLM) | 8.8 | 66.6 | 58 |

The *simple* summary is almost five grades easier than the lecture and under a third of
its length. Basic mode only picks sentences from the transcript, so it is shorter but no
easier to read; it is a fallback for when Ollama is not running, not a replacement.
Generating a summary of a whole lecture with `qwen2.5:3b` took 13 to 17 s. The summary
text is saved next to its scores, so each one can be compared with its lecture.

## Limits of this evaluation

- LibriSpeech is read audiobooks by mostly American speakers. Indian-accented classroom
  speech will score worse. The [Svarah](https://github.com/AI4Bharat/Svarah) benchmark
  of Indian English is the next set to add; we did not run it for this submission.
- The lectures are synthesised speech, which is cleaner than a microphone in a classroom
  with fans and students talking.
- Readability formulas count syllables and sentence length; they do not check that a
  summary is faithful. Reading the summaries in `results/` against the lectures, we found
  no invented facts, but the simple photosynthesis summary drops temperature as a limiting
  factor, and the standard one repeats the lecture almost word for word. Three lectures is
  a small sample.
- Translation (Kannada, Hindi) was checked on sample sentences only, not scored with a
  metric such as chrF on a benchmark like FLORES-200.
