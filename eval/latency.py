"""Stream each sample lecture through Prism's captioning pipeline as if it were live.

Audio arrives in 100 ms chunks on a simulated clock: nothing is processed before it has
been "spoken", and processing time pushes the clock forward. Reports caption lag (how far
the newest words on screen trail the teacher, over every partial and final caption) and
the delay from the end of a sentence to its final caption.
"""

import argparse
import statistics
import time

import jiwer
import numpy as np
from common import lecture_audio, lectures, normalise, write_csv

from prism.asr.streaming import StreamingTranscriber
from prism.asr.whisper import SAMPLE_RATE, SileroDetector, WhisperTranscriber, decode_audio_file

CHUNK_S = 0.1


def stream(pipeline: StreamingTranscriber, audio: np.ndarray) -> list[dict]:
    """Feed audio the way AsrWorker does: everything spoken while it was busy, in one go."""
    clock = 0.0
    fed = 0
    size = int(CHUNK_S * SAMPLE_RATE)
    events = []
    while fed < len(audio):
        clock = max(clock, (fed + size) / SAMPLE_RATE)
        spoken = min(len(audio), int(clock * SAMPLE_RATE))
        started = time.perf_counter()
        produced = pipeline.feed(audio[fed:spoken])
        clock += time.perf_counter() - started
        fed = spoken
        events += [{"event": e, "shown_at": clock} for e in produced]
    started = time.perf_counter()
    produced = pipeline.flush()
    clock += time.perf_counter() - started
    return events + [{"event": e, "shown_at": clock} for e in produced]


def percentile(values: list[float], q: float) -> float:
    return float(np.percentile(values, q)) if values else float("nan")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="small.en")
    parser.add_argument("--voice", default="Rishi", help="macOS voice used to read lectures")
    args = parser.parse_args()

    transcriber = WhisperTranscriber(args.model)
    vad = SileroDetector()
    rows = []
    for name, text in lectures():
        audio = decode_audio_file(lecture_audio(name, text, args.voice))
        events = stream(StreamingTranscriber(transcriber, vad), audio)
        finals = [e for e in events if e["event"].kind == "final"]

        final_delay = [e["shown_at"] - e["event"].end for e in finals]
        lag = [e["shown_at"] - e["event"].end for e in events]

        hypothesis = " ".join(e["event"].text for e in finals)
        rows.append(
            {
                "lecture": name,
                "model": args.model,
                "audio_s": round(len(audio) / SAMPLE_RATE, 1),
                "captions": len(finals),
                "lag_median_s": round(statistics.median(lag), 2),
                "lag_p90_s": round(percentile(lag, 90), 2),
                "final_median_s": round(statistics.median(final_delay), 2),
                "final_p90_s": round(percentile(final_delay, 90), 2),
                "wer": round(jiwer.wer(normalise(text), normalise(hypothesis)), 4),
            }
        )
        print(rows[-1])

    path = write_csv(f"latency_{args.model}.csv", rows)
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
