# API

Prism's pages talk to the server through a small REST API and two WebSockets. Everything
is served from the same port (`8000` by default). FastAPI also serves interactive
documentation at `/docs`.

"Teacher only" means the request must come from the laptop running Prism (`127.0.0.1`
or `::1`), and, if it carries an `Origin` header, that header must name Prism itself.
Anything else gets `403` (or, on the teacher WebSocket, close code `1008`). The `Origin`
check stops a web page open in the teacher's browser from controlling the class.

## REST

### `GET /api/health`

```json
{"status": "ok", "version": "0.1.0", "asr_model": "small.en", "summary_mode": "llm", "translation": true}
```

`summary_mode` is `llm`, `basic` (TextRank, Ollama not running) or `off` (`--no-summary`).

### `GET /api/session`

The current lecture.

```json
{"live": true, "title": "Class 7 Science: Photosynthesis", "students": 23, "confused": 2}
```

### `POST /api/session` (teacher only)

Starts a new lecture; every connected student moves to it.

```json
{"title": "Class 7 Science: Photosynthesis"}
```

`title` is optional, at most 120 characters. Returns `201` with the new session's status,
or `409` while captions are running.

### `POST /api/upload` (teacher only)

Captions a recording instead of the microphone. Send the file as `multipart/form-data` in a
field named `file`. Any format FFmpeg can read works, including MP3, M4A, WAV and MP4.

```json
{"status": "processing", "duration_s": 71.3}
```

| Status | Meaning |
| --- | --- |
| `202` | Accepted; captions arrive over `/ws/student` as they are made. |
| `400` | The file has no readable audio. |
| `409` | The microphone or another upload is already being captioned. |
| `411` | The request did not declare its size with `Content-Length`. |
| `413` | Larger than `PRISM_MAX_UPLOAD_MB`. Checked before the file is read. |

### `POST /api/summary/refresh` (teacher only)

Asks for a summary update now instead of waiting for the next 250 words. Returns `202`;
the summary arrives over `/ws/student`. `503` if summaries are turned off.

### `POST /api/translate`

```json
{"text": "Plants make their own food.", "target": "kan_Knda"}
```

`target` is `kan_Knda` (Kannada) or `hin_Deva` (Hindi); `text` is 1 to 5,000 characters.
Returns `{"text": "..."}`. `503` if translation is not installed, `400` for any other
language.

### `GET /api/export.md`

The lecture as a Markdown file: summary, glossary and timestamped transcript.

### `GET /api/join`

The address students should open and a QR code for it, as inline SVG.

```json
{"url": "http://192.168.0.105:8000/s", "qr_svg": "<svg ...>"}
```

## WebSocket `/ws/teacher` (teacher only)

Other computers are closed with code `1008`.

The client sends:

| Message | Meaning |
| --- | --- |
| `{"type": "start"}` | Start captioning the microphone. |
| binary | 16 kHz mono signed 16-bit little-endian PCM. The console sends 100 ms frames. |
| `{"type": "stop"}` | Stop. The last sentence is finished and the summary is updated. |

Closing the socket also stops captioning.

The server sends:

| Message | Meaning |
| --- | --- |
| `{"type": "state", "recording": true}` | Captioning started or stopped. |
| `{"type": "error", "message": "..."}` | Could not start, for example because an upload is running. |

## WebSocket `/ws/student`

On connect the server sends the lecture so far:

```json
{
  "type": "history",
  "segments": [{"type": "caption", "id": 1, "start": 0.4, "end": 5.9, "text": "Good morning, everyone."}],
  "summary": null,
  "status": {"live": true, "title": "...", "students": 23, "confused": 0}
}
```

Then, as the lecture goes on:

| Message | Meaning |
| --- | --- |
| `{"type": "partial", "text": "..."}` | The sentence being spoken, updated about once a second. Replace the previous partial. |
| `{"type": "caption", "id", "start", "end", "text"}` | A finished sentence. `start` and `end` are seconds from the start of captioning. Clears the partial. |
| `{"type": "summary", "mode", "key_points", "simple", "standard", "terms"}` | The whole summary, replacing the previous one. `mode` is `llm` or `basic`; `terms` is a list of `{"term", "meaning"}`. |
| `{"type": "status", "live", "title", "students", "confused"}` | Sent when any of these change. |
| `{"type": "pong"}` | Reply to `ping`. |

The client may send:

| Message | Meaning |
| --- | --- |
| `{"type": "ping"}` | Optional keep-alive for other clients; answered with `pong`. |
| `{"type": "confused"}` | "Didn't catch that". Counted at most once every 10 s per connection; the teacher sees only the total. |

A student who falls more than 256 messages behind is disconnected with code `1013` and
should reconnect; the `history` message brings them up to date. When the teacher starts a
new lecture, the server sends a fresh `history` for it.
