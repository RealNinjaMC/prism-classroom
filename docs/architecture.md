# Architecture

Prism is one Python process on the teacher's laptop. It serves two web pages, the teacher
console (`/`) and the student view (`/s`), and does all speech recognition, summarising and
translation itself. Students need only a browser on the same network.

```mermaid
flowchart TB
    subgraph teacher["Teacher console (browser on the laptop)"]
        mic["getUserMedia + AudioWorklet<br>downsample to 16 kHz Int16"]
    end
    subgraph server["prism (FastAPI, one process)"]
        ws_t["/ws/teacher"]
        upload["POST /api/upload"]
        classroom["Classroom<br>one audio source at a time"]
        worker["AsrWorker thread<br>StreamingTranscriber"]
        vad["Silero VAD"]
        whisper["faster-whisper<br>small.en int8"]
        session["ClassSession<br>fan-out queues"]
        db[("SQLite<br>~/.prism/prism.db")]
        summary["SummaryService"]
        llm["Ollama qwen2.5:3b"]
        textrank["TextRank fallback"]
        nllb["NLLB-200 600M int8"]
        ws_s["/ws/student"]
    end
    subgraph students["Student devices"]
        view["Student view<br>settings in localStorage<br>speechSynthesis for read-aloud"]
    end

    mic -- "binary frames, 100 ms" --> ws_t --> classroom
    upload --> classroom
    classroom --> worker
    worker --> vad
    worker --> whisper
    worker -- "partial / final events" --> session
    session --> db
    session -- "every 250 new words" --> summary
    summary --> llm
    summary -.-> textrank
    session --> ws_s --> view
    view -- "POST /api/translate" --> nllb
```

## Audio path

1. The teacher console asks for the microphone and runs `pcm-worklet.js`, an
   AudioWorklet that averages the browser's 44.1 or 48 kHz audio down to 16 kHz and sends
   100 ms frames of 16-bit PCM over `/ws/teacher`.
2. `AsrWorker` (`asr/worker.py`) receives frames on the event loop and hands them to a
   background thread through a queue, so Whisper never blocks the server.
3. When Whisper is slower than real time for a moment, audio piles up in the queue. The
   worker takes everything that is waiting and feeds it in one call, so captions catch up
   instead of drifting further behind (see the bug described in
   [eval/README.md](../eval/README.md#2-live-latency)).
4. `StreamingTranscriber` (`asr/streaming.py`) keeps a buffer of unfinished speech. Once
   a second it runs Silero VAD over the buffer and decides:
   - a pause of 0.6 s or more after speech closes an utterance, which Whisper transcribes
     as a **final** caption;
   - an utterance longer than 15 s is cut at its longest pause; speech with no pause at
     all is cut at exactly 15 s, which can split a word between two captions;
   - otherwise the unfinished utterance is transcribed as a **partial** caption.

   One call closes every finished utterance in the buffer, so an uploaded recording or a
   burst of queued audio still comes out one sentence per caption.
5. The last final caption is passed to Whisper as the prompt for the next one, which keeps
   spelling of names and subject words consistent. Known Whisper hallucinations on
   silence ("Thank you.", "Thanks for watching!") are dropped.

An uploaded recording takes the same path with partials turned off.

## Sessions and fan-out

`Classroom` (`classroom.py`) owns the current `ClassSession` and makes sure only one
audio source, microphone or upload, runs at a time. Starting a new lecture moves every
connected student to it.

`ClassSession` (`session.py`) writes each final caption to SQLite and puts every message
into one bounded `asyncio.Queue` per connected student. A student whose queue fills up (a
phone that went to sleep) is dropped and reconnects by itself, so one slow device never
slows the class down. A student who joins late receives a `history` message with the whole
lecture so far.

Partial captions are broadcast but not stored. Audio is never stored.

## Summaries

After every 250 new words of final captions, and when captioning stops, `SummaryService`
(`summary/service.py`) asks the language model to update the summary. It sends the
previous summary and only the new text, so the cost of an update does not grow with the
length of the lecture. The model must answer with JSON that matches `LectureSummary`
(`summary/models.py`): key points, a *simple* and a *standard* explanation, and glossary
terms. Only one update runs per session at a time.

If Ollama is not running, or its answer does not validate, Prism uses `TextRankSummarizer`
(`summary/extractive.py`), which picks the most central sentences of the transcript. The
student view says which kind of summary it is showing.

## Translation

`NllbTranslator` (`translate.py`) runs a CTranslate2 int8 build of NLLB-200 distilled 600M
on the CPU. Students request translations sentence by sentence through
`POST /api/translate`; results are kept in a small LRU cache on the server and in a map in
the student's browser, so thirty students reading the same caption cost one translation.
A sentence takes about 0.3 s on the test laptop.

## Student view

The student page is plain HTML, CSS and ES modules with no build step and no external
requests. Reading settings live in `localStorage` on the student's device and are applied
with CSS custom properties. Read-aloud uses the browser's `speechSynthesis`, so it costs
the server nothing and uses voices the student already has.

## Security model

Prism is meant for a trusted classroom network. Anyone on the network can read the
captions, which is the point. Only requests from the laptop itself (`127.0.0.1` or `::1`)
can start captioning, upload a recording or start a new lecture; the same check guards the
teacher WebSocket. Uploads are capped at `PRISM_MAX_UPLOAD_MB`, written to a temporary
folder and deleted once decoded. Translation requests are limited to 5,000 characters.
There is no TLS: browsers only allow microphone access on `localhost`, which is why the
teacher console must be opened on the laptop.

## Source layout

```text
src/prism/
  __main__.py          command-line entry point
  app.py               FastAPI app factory
  config.py            PRISM_* settings
  engines.py           loads Whisper, VAD, summariser and translator once
  classroom.py         one lecture at a time, one audio source at a time
  session.py           captions, summary state, fan-out to students
  storage.py           SQLite
  asr/                 streaming transcription
  summary/             language-model and TextRank summaries
  translate.py         NLLB-200
  export.py            Markdown notes
  routes/              REST, WebSockets and pages
  web/                 HTML, CSS, JavaScript and fonts
```
