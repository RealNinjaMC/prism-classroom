# Responsible AI

Prism puts three AI models between a teacher and students who depend on what those models
produce. A wrong caption or a summary that leaves out the important part can do real harm
to a student who has no other way to follow the lecture. This page sets out what we did
about that, and what is still open.

## Privacy

- **Nothing leaves the laptop.** Speech recognition, summaries and translation all run
  locally. Prism makes no network requests to outside services while it runs; the student
  page loads no fonts, scripts or analytics from anywhere else. (If `PRISM_OLLAMA_HOST` is
  pointed at another machine, lecture text goes there. The default is the laptop itself.)
- **Audio is never saved.** Microphone audio is held in memory only until it has been
  transcribed. An uploaded recording is written to a temporary folder, decoded, and
  deleted before captioning starts.
- **Caption text is saved** in `~/.prism/prism.db` on the laptop, so a student who joins
  late can catch up and the teacher can export notes. Delete that file to remove every
  lecture.
- **Nothing is collected about students.** There are no accounts, names, cookies or device
  identifiers. Reading settings are stored in the student's own browser. The only thing
  the teacher learns is how many students are connected and how many times "Didn't catch
  that" was pressed, not by whom. The button counts at most once every 10 seconds per
  device, so one student cannot flood the count.
- **Tell the class.** Teachers should say at the start of a lecture that captions are being
  made and kept on the laptop, so nobody is transcribed without knowing.
- **Only the teacher controls the class.** Starting captions, uploading a recording and
  starting a new lecture only work from the laptop itself.

## Being honest about what the AI wrote

- Summaries are always labelled in the student view: either "Written by AI from the
  captions" with a reminder to check anything important with the teacher, or "Basic
  summary" when the sentences were picked straight from the transcript.
- The summary model is instructed to use only what the teacher said and to add no facts,
  examples or opinions of its own. Its answer must match a fixed JSON schema; if it does
  not, Prism shows the basic summary instead of a broken or partial one.
- Captions marked as in progress are shown in grey and replaced by the final version, so
  students can tell a guess from a finished sentence.
- Whisper sometimes "hears" stock phrases such as "Thank you." or "Thanks for watching!"
  in silence. Prism drops these known phrases instead of showing them as speech.

## Known limits and bias

- **Accents.** Whisper's accuracy was measured on LibriSpeech, read audiobooks by mostly
  American speakers (3.6% word error rate), and on lectures read by a synthetic Indian
  English voice. Real Indian classrooms, with regional accents, code-switching and
  background noise, will do worse. We have not yet measured this on
  [Svarah](https://github.com/AI4Bharat/Svarah), a benchmark of Indian-accented English;
  that is the first item on the roadmap.
- **Subject words.** Rare names and technical terms are the words most often misheard,
  and they are often the words that matter most. Prism passes the last caption to Whisper
  as context to keep spelling consistent, but cannot fix a word it never recognised.
- **Summaries leave things out.** In our checks the summaries added no invented facts, but
  the *simple* summary of the photosynthesis lecture dropped one of the three factors the
  teacher listed. A summary is a reading aid, not a replacement for the transcript, which
  is always one tab away.
- **Translation** into Kannada and Hindi was checked on sample sentences, not scored on
  a benchmark such as FLORES-200.
- **One speaker.** Only the teacher's microphone is captioned. Students' questions are
  usually missed.

## Not a replacement for people

Prism is meant for the many classrooms that have no support at all, not to replace
support that exists. It does not replace a sign-language interpreter for a Deaf student
whose first language is sign, a human captioner for exams or assessments, or a special
educator. Where a student's access to a lesson matters legally or for grading, a person
should check the transcript.

## Licences

The NLLB-200 translation model is licensed CC-BY-NC 4.0, which allows non-commercial use
only. Prism's translation feature is therefore for teaching and research; anyone
building a commercial product on Prism must swap in a different translation model. The
Qwen2.5 3B summary model is under the Qwen Research Licence. Model weights are
downloaded by the setup scripts and not redistributed in this repository.
