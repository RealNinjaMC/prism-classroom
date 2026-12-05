import argparse
import dataclasses
import logging
import sys

import uvicorn

from prism import __version__
from prism.app import create_app
from prism.config import load_settings
from prism.engines import build_engines
from prism.network import lan_addresses
from prism.translate import SUPPORTED


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="prism", description="Live captions, read-aloud and summaries for a classroom."
    )
    parser.add_argument("--port", type=int, help="port to listen on (default 8000)")
    parser.add_argument("--asr-model", help="Whisper model, e.g. base.en or small.en")
    parser.add_argument(
        "--no-summary", action="store_true", help="turn off lecture summaries and glossary"
    )
    parser.add_argument("--version", action="version", version=f"prism {__version__}")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        settings = load_settings()
    except ValueError as error:
        print(f"prism: {error}", file=sys.stderr)
        return 2
    overrides = {"port": args.port, "asr_model": args.asr_model}
    settings = dataclasses.replace(
        settings, **{k: v for k, v in overrides.items() if v is not None}
    )

    print(f"Loading speech model '{settings.asr_model}'...", flush=True)
    engines = build_engines(settings, summaries_enabled=not args.no_summary)
    summary_mode = engines.summaries.mode if engines.summaries else "off"
    translation = ", ".join(SUPPORTED.values()) if engines.translator else "off"

    print(
        f"\n  Prism {__version__} is ready\n"
        f"  Teacher console:  http://localhost:{settings.port}\n"
        + "".join(f"  Students join:    http://{ip}:{settings.port}/s\n" for ip in lan_addresses())
        + f"  Summaries:        {summary_mode}\n"
        + f"  Translation:      {translation}\n",
        flush=True,
    )
    uvicorn.run(
        create_app(settings, engines),
        host=settings.host,
        port=settings.port,
        log_level="warning",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
