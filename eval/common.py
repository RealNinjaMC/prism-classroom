import csv
import re
import shutil
import subprocess
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
DATA_DIR = EVAL_DIR / "data"
RESULTS_DIR = EVAL_DIR / "results"
LECTURES_DIR = EVAL_DIR / "lectures"


def normalise(text: str) -> str:
    """Lowercase, drop punctuation and collapse spaces, as Whisper's English scoring does."""
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    text = re.sub(r"'(?!\w)|(?<!\w)'", " ", text)
    return " ".join(text.split())


def lectures() -> list[tuple[str, str]]:
    return [(path.stem, path.read_text().strip()) for path in sorted(LECTURES_DIR.glob("*.txt"))]


def lecture_audio(name: str, text: str, voice: str = "Rishi") -> Path:
    """Speak a lecture with macOS `say` once and reuse the recording afterwards."""
    path = DATA_DIR / "lectures" / f"{name}.aiff"
    if path.exists():
        return path
    if shutil.which("say") is None:
        raise SystemExit(f"{path} is missing. Record it, or run this on macOS to synthesise it.")
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["say", "-v", voice, "-o", str(path), text], check=True)
    return path


def write_csv(name: str, rows: list[dict]) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / name
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path
