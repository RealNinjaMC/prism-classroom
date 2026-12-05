"""Fetch the models Prism needs so the classroom demo works without internet."""

import argparse
import shutil
import subprocess
import sys

from faster_whisper import download_model

from prism.config import load_settings


def main() -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asr-model", default=settings.asr_model)
    parser.add_argument("--ollama-model", default=settings.ollama_model)
    args = parser.parse_args()

    print(f"Downloading Whisper model '{args.asr_model}'...")
    print(f"  saved to {download_model(args.asr_model)}")
    print("Kannada and Hindi translation is optional: run scripts/convert_nllb.sh to add it.")

    if shutil.which("ollama") is None:
        print("Ollama is not installed; summaries will use the basic fallback.")
        print("Install it from https://ollama.com and run this script again.")
        return 1
    print(f"Pulling summary model '{args.ollama_model}' with Ollama...")
    return subprocess.run(["ollama", "pull", args.ollama_model], check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
