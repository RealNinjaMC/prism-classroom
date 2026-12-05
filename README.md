<p align="center">
  <img src="src/prism/web/img/prism.svg" width="72" alt="">
</p>

<h1 align="center">Prism</h1>

<p align="center">
  Live captions, read-aloud, simple summaries and translation for every student in the room.<br>
  Runs on the teacher's laptop. No internet, no accounts, no cloud.
</p>

<p align="center">
  <img src="docs/images/teacher.png" width="860" alt="The teacher console showing a live transcript of a photosynthesis lecture, a QR code for students to join, and the number of students connected.">
</p>

## The problem

A lecture is a stream of speech. If you are deaf or hard of hearing, if you have dyslexia
or an auditory processing difficulty, or if English is not your first language, that
stream moves too fast and disappears the moment it is spoken. Human captioners and
interpreters are rare and expensive, and most cloud captioning tools need a reliable
internet connection and send classroom audio to a third party.

Prism turns the teacher's laptop into a small classroom server. It listens to the teacher,
writes captions as they speak, and every student opens those captions on their own phone or
laptop, shaped to what they need.

## Who it helps

| Student | What Prism gives them |
| --- | --- |
| Deaf or hard of hearing | Captions within about a second and a half, a full transcript to scroll back through |
| Dyslexic | OpenDyslexic or Atkinson Hyperlegible font, larger text, more line spacing, a narrow reading column, cream or dark backgrounds |
| Low vision | Text up to 48 px, a high-contrast theme, everything reachable by keyboard and screen reader |
| Learning in a second language | A short *simple* summary, a glossary of subject words, and captions in Kannada or Hindi |
| Anyone who missed something | A "Didn't catch that" button that quietly tells the teacher, and notes to download after class |

## Features

- **Live captions.** Whisper speech recognition with voice activity detection. A grey
  in-progress line updates about once a second; each sentence is then replaced by a
  corrected final caption.
- **Join by QR code.** Students scan the code on the teacher's screen. No app, no login.
- **Per-student reading settings**, saved on the student's own device: font, size, line
  spacing, column width and four colour themes.
- **Read aloud.** Captions or the summary are spoken by the student's own device, at the
  voice and speed they pick.
- **Summaries that keep up.** Every 250 words, a local language model updates a summary
  of the whole lecture at two reading levels, a list of key points and a glossary. If the
  model is not running, Prism falls back to picking the most central sentences.
- **Kannada and Hindi.** Captions, summaries and the glossary can be translated on the
  laptop with NLLB-200 (optional download).
- **Caption a recording.** The teacher can upload an audio or video file of a past lecture
  instead of using the microphone.
- **Notes for later.** One Markdown file with the summary, glossary and timestamped
  transcript.

<table>
  <tr>
    <td><img src="docs/images/student-captions.png" alt="Student view with large captions on a light background."></td>
    <td><img src="docs/images/student-summary.png" alt="Student summary tab with a simple explanation and key points."></td>
  </tr>
  <tr>
    <td><img src="docs/images/student-settings.png" alt="Reading settings panel with the dyslexia font and dark theme turned on."></td>
    <td><img src="docs/images/student-kannada.png" alt="Captions translated into Kannada."></td>
  </tr>
</table>

## How it works

```mermaid
flowchart LR
    mic["Teacher's microphone<br>(browser, 16 kHz PCM)"] -- WebSocket --> worker
    file["Uploaded recording"] --> worker
    subgraph laptop["Teacher's laptop"]
        worker["ASR worker<br>Silero VAD + Whisper"] --> session["Class session<br>SQLite"]
        session -- "every 250 words" --> summary["Summaries<br>Ollama qwen2.5:3b<br>or TextRank"]
        summary --> session
        translate["NLLB-200<br>Kannada, Hindi"]
    end
    session -- WebSocket --> students["Student phones and laptops"]
    students -- "POST /api/translate" --> translate
```

The teacher's browser captures the microphone, downsamples it to 16 kHz and streams it to
the server. A background thread runs voice activity detection and Whisper; captions go to
every connected student over WebSockets and are stored in SQLite so a student who joins
late gets the whole lecture. Text-to-speech runs in each student's browser, so read-aloud
costs the laptop nothing. More in [docs/architecture.md](docs/architecture.md).

## Quick start

You need Python 3.12 and [uv](https://docs.astral.sh/uv/). For full summaries, install
[Ollama](https://ollama.com); Prism still works without it.

```bash
git clone https://github.com/RealNinjaMC/prism-classroom.git prism
cd prism
uv sync
uv run python scripts/download_models.py   # Whisper small.en and qwen2.5:3b, about 2.5 GB
uv run prism
```

Prism prints two addresses:

```text
  Prism 0.1.0 is ready
  Teacher console:  http://localhost:8000
  Students join:    http://192.168.0.105:8000/s
```

Open the teacher console on the laptop, press **Start captions**, and ask students to scan
the QR code. Students must be on the same Wi-Fi network or phone hotspot as the laptop.
Step-by-step instructions for macOS, Windows and Linux, and for classrooms without Wi-Fi,
are in [docs/setup.md](docs/setup.md).

To add Kannada and Hindi (about 600 MB, needs 5 GB free while converting):

```bash
scripts/convert_nllb.sh
uv sync --extra translation
uv run --extra translation prism
```

## Configuration

Settings are read from environment variables. Command-line flags override them.

| Variable | Flag | Default | What it does |
| --- | --- | --- | --- |
| `PRISM_HOST` | | `0.0.0.0` | Address to listen on. `0.0.0.0` lets students on the network connect. |
| `PRISM_PORT` | `--port` | `8000` | Port for the teacher console and student page. |
| `PRISM_DATA_DIR` | | `~/.prism` | Where the database and translation model are kept. |
| `PRISM_ASR_MODEL` | `--asr-model` | `small.en` | Whisper model. `base.en` is three times faster and a little less accurate. |
| `PRISM_ASR_COMPUTE_TYPE` | | `int8` | CTranslate2 compute type for Whisper. |
| `PRISM_OLLAMA_HOST` | | `http://127.0.0.1:11434` | Where Ollama is running. |
| `PRISM_OLLAMA_MODEL` | | `qwen2.5:3b` | Model used for summaries and the glossary. |
| `PRISM_SUMMARY_EVERY_WORDS` | | `250` | New words of lecture before the summary is updated. |
| `PRISM_NLLB_DIR` | | `~/.prism/models/nllb-600m-int8` | Converted NLLB-200 model for translation. |
| `PRISM_MAX_UPLOAD_MB` | | `200` | Largest recording the teacher can upload. |
| | `--no-summary` | | Turn summaries and the glossary off. |

## Results

Measured on a MacBook Air (Apple M5, 16 GB), CPU only. Method, raw data and limits are in
[eval/README.md](eval/README.md).

| Question | Measure | Result |
| --- | --- | --- |
| Are captions accurate? | Word error rate, LibriSpeech test-clean, 100 utterances | **3.6%** (`small.en`) |
| Do they keep up? | Median caption lag, three lectures read in Indian English | **1.4 s** (`small.en`), **0.4 s** (`base.en`) |
| Are summaries easier to read? | Flesch-Kincaid grade, lecture vs. *simple* summary | **8.1 → 3.4** |

## Limitations

- Accuracy was measured on read audiobooks and synthetic Indian-English speech. Real
  classrooms have fans, echo and students talking, and captions will be worse there. A
  clip-on or USB microphone helps more than any setting.
- Prism captions one speaker, the teacher. Questions from students are not captioned
  unless they are close to the microphone.
- English speech only. Translation goes from English into Kannada or Hindi; it was checked
  on sample sentences, not scored on a benchmark.
- Summaries can leave out details. They are labelled as AI-written in the student view.
- Read-aloud uses the voices installed on the student's device; some phones have no
  Kannada or Hindi voice.

## Responsible AI

Everything runs on the teacher's laptop: audio never leaves it and is not saved, only the
caption text is. Students do not sign in and Prism keeps nothing about them except an
anonymous count of "Didn't catch that" presses. Only the laptop itself can start captions,
upload recordings or start a new lecture. The language model is told to use only what the
teacher said, and its summaries are always shown as AI-written. Details, and what we did
not get to, in [docs/responsible-ai.md](docs/responsible-ai.md).

## Roadmap

- Score captions on Indian-accented classroom speech ([Svarah](https://github.com/AI4Bharat/Svarah))
- Caption Kannada and Hindi speech, not only English
- Caption questions from students with a second microphone
- A single installer for Windows so teachers do not need a terminal
- Sign-language video alongside captions

## Development

```bash
uv sync
uv run pytest          # fast tests, no models needed
uv run pytest -m slow  # also runs Whisper on real audio
uv run ruff check . && uv run ruff format --check .
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/api.md](docs/api.md).

## Team

Built for the Portfolio Building Projects 2026 challenge, topic E3: Accessible Classroom
Assistant.

- Thanushree A
- Thara G
- Tharun Ramesh
- Uday G M
- V Tharun

## Credits and licences

Prism is released under the [MIT licence](LICENSE). It is built on:

| Project | Used for | Licence |
| --- | --- | --- |
| [Whisper](https://github.com/openai/whisper) via [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Speech recognition | MIT |
| [Silero VAD](https://github.com/snakers4/silero-vad) | Detecting speech and pauses | MIT |
| [Qwen2.5](https://github.com/QwenLM/Qwen2.5) 3B via [Ollama](https://ollama.com) | Summaries and glossary | Qwen Research Licence (3B); Ollama: MIT |
| [NLLB-200](https://github.com/facebookresearch/fairseq/tree/nllb) distilled 600M via [CTranslate2](https://github.com/OpenNMT/CTranslate2) | Kannada and Hindi translation | **CC-BY-NC 4.0**, non-commercial use only; CTranslate2: MIT |
| [FastAPI](https://fastapi.tiangolo.com) and [Uvicorn](https://www.uvicorn.org) | Web server | MIT, BSD-3-Clause |
| [segno](https://github.com/heuer/segno) | QR codes | BSD-3-Clause |
| [OpenDyslexic](https://opendyslexic.org) | Dyslexia-friendly font | SIL Open Font License |
| [Atkinson Hyperlegible](https://www.brailleinstitute.org/freefont/) | Default reading font | SIL Open Font License |
| [LibriSpeech](https://www.openslr.org/12) | Accuracy evaluation | CC BY 4.0 |

The model weights are downloaded by the setup scripts and are not part of this repository.
Because of the NLLB-200 licence, the translation feature may only be used for
non-commercial purposes such as teaching.
