"""Word error rate and speed of Prism's speech model on LibriSpeech test-clean.

Download test-clean once (346 MB) into eval/data:
    curl -L https://openslr.magicdatatech.com/resources/12/test-clean.tar.gz | tar xz -C eval/data
"""

import argparse
import time
from pathlib import Path

import jiwer
from common import DATA_DIR, normalise, write_csv

from prism.asr.whisper import SAMPLE_RATE, WhisperTranscriber, decode_audio_file


def utterances(root, limit: int):
    found = []
    for transcript in sorted(root.glob("*/*/*.trans.txt")):
        for line in transcript.read_text().splitlines():
            key, text = line.split(" ", 1)
            found.append((key, transcript.parent / f"{key}.flac", text))
    if not found:
        raise SystemExit(f"No LibriSpeech transcripts under {root}. See --help.")
    step = max(1, len(found) // limit)
    return found[::step][:limit]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--model", default="small.en")
    parser.add_argument("--n", type=int, default=100, help="utterances, spread across speakers")
    parser.add_argument("--data", default=DATA_DIR / "LibriSpeech" / "test-clean")
    args = parser.parse_args()

    transcriber = WhisperTranscriber(args.model)
    rows = []
    for key, audio_path, reference in utterances(Path(args.data), args.n):
        audio = decode_audio_file(audio_path)
        started = time.perf_counter()
        hypothesis = transcriber.transcribe(audio, None)
        elapsed = time.perf_counter() - started
        rows.append(
            {
                "utterance": key,
                "audio_s": round(len(audio) / SAMPLE_RATE, 2),
                "processing_s": round(elapsed, 3),
                "reference": normalise(reference),
                "hypothesis": normalise(hypothesis),
            }
        )

    wer = jiwer.wer([r["reference"] for r in rows], [r["hypothesis"] for r in rows])
    rtf = sum(r["processing_s"] for r in rows) / sum(r["audio_s"] for r in rows)
    write_csv(f"wer_librispeech_{args.model}.csv", rows)
    summary = write_csv(
        f"wer_summary_{args.model}.csv",
        [
            {
                "model": args.model,
                "dataset": "librispeech-test-clean",
                "utterances": len(rows),
                "audio_min": round(sum(r["audio_s"] for r in rows) / 60, 1),
                "wer": round(wer, 4),
                "real_time_factor": round(rtf, 3),
            }
        ],
    )
    print(f"{args.model}: WER {wer:.2%}, real-time factor {rtf:.2f} -> {summary}")


if __name__ == "__main__":
    main()
