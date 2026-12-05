import { connect } from "./socket.js";
import { clock, errorText, plural } from "./format.js";

const TEACHER_FEEDS = 1;
const METER_FLOOR_DB = -60;
const NEAR_BOTTOM_PX = 48;

const $ = (id) => document.getElementById(id);
const ui = {
  recordButton: $("record-button"),
  recordState: document.querySelector(".record-state"),
  recordLabel: $("record-label"),
  recordClock: $("record-clock"),
  connection: $("connection"),
  lectureForm: $("lecture-form"),
  lectureTitle: $("lecture-title"),
  heading: $("lecture-heading"),
  count: $("transcript-count"),
  scroller: $("transcript-scroll"),
  empty: $("transcript-empty"),
  transcript: $("transcript"),
  partial: $("partial"),
  jumpLive: $("jump-live"),
  joinQr: $("join-qr"),
  joinUrl: $("join-url"),
  copyLink: $("copy-link"),
  students: $("students-count"),
  confused: $("confused-count"),
  micSelect: $("mic-select"),
  meter: $("meter"),
  micMessage: $("mic-message"),
  uploadForm: $("upload-form"),
  uploadFile: $("upload-file"),
  uploadProgress: $("upload-progress"),
  uploadMessage: $("upload-message"),
  summaryMode: $("summary-mode"),
  summaryPoints: $("summary-points"),
  summaryMessage: $("summary-message"),
  refreshSummary: $("refresh-summary"),
  engineAsr: $("engine-asr"),
  engineSummary: $("engine-summary"),
  engineTranslation: $("engine-translation"),
};

const state = {
  recording: false,
  live: false,
  starting: false,
  upload: null,
  captions: 0,
  audio: null,
  startedAt: 0,
  clockTimer: 0,
};

function say(element, text, tone = "info") {
  element.textContent = text;
  element.dataset.tone = tone;
}

function render() {
  const captioningUpload = state.live && !state.recording;
  const mode = state.recording ? "recording" : captioningUpload ? "upload" : "idle";
  ui.recordState.dataset.state = mode;
  ui.recordLabel.textContent = {
    recording: "Recording",
    upload: "Captioning a recording",
    idle: "Not recording",
  }[mode];
  ui.recordClock.hidden = !state.recording;
  ui.recordButton.textContent = state.recording ? "Stop captions" : "Start captions";
  ui.recordButton.setAttribute("aria-pressed", String(state.recording));
  ui.recordButton.disabled = captioningUpload || state.starting;
  ui.micSelect.disabled = state.recording;
  ui.uploadForm.querySelector("button").disabled = state.live || state.upload !== null;
  ui.lectureForm.querySelector("button").disabled = state.live;
  ui.empty.hidden = state.captions > 0 || ui.partial.textContent !== "";
  ui.count.textContent = state.captions ? `${plural(state.captions, "caption")} so far` : "No captions yet";
}

function nearBottom() {
  const { scrollHeight, scrollTop, clientHeight } = ui.scroller;
  return scrollHeight - scrollTop - clientHeight < NEAR_BOTTOM_PX;
}

function keepLatestInView(wasNearBottom) {
  if (wasNearBottom) {
    ui.scroller.scrollTop = ui.scroller.scrollHeight;
  }
  ui.jumpLive.hidden = nearBottom();
}

function captionItem(caption) {
  const item = document.createElement("li");
  item.dataset.id = caption.id;
  const time = document.createElement("time");
  time.textContent = clock(caption.start);
  const text = document.createElement("span");
  text.textContent = caption.text;
  item.append(time, text);
  return item;
}

function addCaption(caption) {
  const last = ui.transcript.lastElementChild;
  if (last && caption.id <= Number(last.dataset.id)) return;
  const follow = nearBottom();
  ui.transcript.append(captionItem(caption));
  ui.partial.textContent = "";
  state.captions += 1;
  render();
  keepLatestInView(follow);
}

function setPartial(text) {
  const follow = nearBottom();
  ui.partial.textContent = text;
  render();
  keepLatestInView(follow);
}

function renderStatus(status) {
  state.live = status.live;
  ui.heading.textContent = status.title;
  document.title = `${status.title} | Prism`;
  ui.students.textContent = Math.max(0, status.students - TEACHER_FEEDS);
  ui.confused.textContent = status.confused;
  if (status.confused > 0) ui.confused.dataset.raised = "";
  else delete ui.confused.dataset.raised;
  trackUpload(status);
  render();
}

function trackUpload(status) {
  const upload = state.upload;
  if (!upload) return;
  if (status.live && !state.recording) upload.sawLive = true;
  else if (!status.live && upload.sawLive) upload.finished = true;
  if (upload.finished && upload.accepted) finishUpload();
}

function finishUpload() {
  state.upload = null;
  say(ui.uploadMessage, "Finished captioning the recording.");
}

function renderSummary(summary) {
  if (!summary) {
    ui.summaryPoints.replaceChildren();
    ui.summaryMode.textContent = "Builds up as the lecture goes on.";
    return;
  }
  ui.summaryPoints.replaceChildren(
    ...summary.key_points.map((point) => {
      const item = document.createElement("li");
      item.textContent = point;
      return item;
    }),
  );
  const terms = plural(summary.terms.length, "glossary term");
  ui.summaryMode.textContent =
    summary.mode === "llm"
      ? `Written by the local language model, with ${terms}.`
      : "Basic summary: the most central sentences from the lecture.";
  say(ui.summaryMessage, `Updated at ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.`);
}

function renderHistory(history) {
  ui.transcript.replaceChildren(...history.segments.map(captionItem));
  ui.partial.textContent = "";
  state.captions = history.segments.length;
  renderSummary(history.summary);
  if (!history.summary) ui.summaryMessage.textContent = "";
  renderStatus(history.status);
  keepLatestInView(true);
}

connect("/ws/student", {
  onMessage(message) {
    if (message.type === "history") renderHistory(message);
    else if (message.type === "caption") addCaption(message);
    else if (message.type === "partial") setPartial(message.text);
    else if (message.type === "status") renderStatus(message);
    else if (message.type === "summary") renderSummary(message);
  },
  onStatus(status) {
    ui.connection.hidden = status === "open";
    ui.connection.textContent = "Lost contact with the Prism server. Reconnecting.";
  },
});

const control = connect("/ws/teacher", {
  onMessage(message) {
    if (message.type === "state") {
      state.starting = false;
      if (message.recording) beginClock();
      else stopLocally();
    } else if (message.type === "error") {
      state.starting = false;
      stopLocally();
      say(ui.micMessage, message.message, "error");
    }
  },
  onStatus(status) {
    if (status !== "open" && (state.recording || state.starting)) {
      state.starting = false;
      stopLocally();
      say(ui.micMessage, "Recording stopped because the connection dropped. Press Start captions to continue.", "error");
    }
  },
});

function beginClock() {
  state.recording = true;
  state.startedAt = performance.now();
  ui.recordClock.textContent = clock(0);
  clearInterval(state.clockTimer);
  state.clockTimer = setInterval(() => {
    ui.recordClock.textContent = clock((performance.now() - state.startedAt) / 1000);
  }, 500);
  render();
}

function stopLocally() {
  state.recording = false;
  clearInterval(state.clockTimer);
  closeMicrophone();
  render();
}

function showLevel(rms) {
  const db = 20 * Math.log10(rms || 1e-6);
  const level = Math.round(Math.max(0, Math.min(1, (db - METER_FLOOR_DB) / -METER_FLOOR_DB)) * 6);
  ui.meter.dataset.level = String(level);
  ui.meter.setAttribute("aria-valuenow", String(level));
}

async function openMicrophone(deviceId) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      deviceId: deviceId ? { exact: deviceId } : undefined,
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  });
  const context = new AudioContext();
  try {
    await context.audioWorklet.addModule("/static/js/pcm-worklet.js");
  } catch (error) {
    stream.getTracks().forEach((track) => track.stop());
    await context.close();
    throw error;
  }
  const source = context.createMediaStreamSource(stream);
  const downsampler = new AudioWorkletNode(context, "pcm-downsampler", { numberOfOutputs: 0 });
  downsampler.port.onmessage = ({ data }) => {
    showLevel(data.rms);
    if (state.recording) control.send(data.pcm);
  };
  source.connect(downsampler);
  state.audio = { stream, context };
  await listMicrophones();
}

function closeMicrophone() {
  if (!state.audio) return;
  state.audio.stream.getTracks().forEach((track) => track.stop());
  state.audio.context.close();
  state.audio = null;
  showLevel(0);
}

async function listMicrophones() {
  const devices = await navigator.mediaDevices.enumerateDevices();
  const inputs = devices.filter((device) => device.kind === "audioinput" && device.deviceId);
  const chosen = ui.micSelect.value;
  const options = inputs.map((device, index) => new Option(device.label || `Microphone ${index + 1}`, device.deviceId));
  ui.micSelect.replaceChildren(new Option("Default microphone", ""), ...options);
  ui.micSelect.value = inputs.some((device) => device.deviceId === chosen) ? chosen : "";
}

function microphoneProblem(error) {
  if (!window.isSecureContext || !navigator.mediaDevices) {
    return "The microphone only works when this page is opened as http://localhost on the teacher's computer.";
  }
  if (error.name === "NotAllowedError") {
    return "Microphone access is blocked. Allow it from the browser's address bar, then press Start captions again.";
  }
  if (error.name === "NotFoundError" || error.name === "OverconstrainedError") {
    return "No microphone found. Plug one in, pick another input, or caption a recording instead.";
  }
  return `The microphone could not start: ${error.message}`;
}

ui.recordButton.addEventListener("click", async () => {
  if (state.recording) {
    control.send({ type: "stop" });
    return;
  }
  ui.recordButton.disabled = true;
  say(ui.micMessage, "");
  try {
    await openMicrophone(ui.micSelect.value);
  } catch (error) {
    say(ui.micMessage, microphoneProblem(error), "error");
    render();
    return;
  }
  if (control.send({ type: "start" })) {
    state.starting = true;
  } else {
    closeMicrophone();
    say(ui.micMessage, "Not connected to the Prism server yet. Try again in a moment.", "error");
  }
  render();
});

ui.lectureForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const title = ui.lectureTitle.value.trim();
  const response = await fetch("/api/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  if (response.ok) {
    ui.lectureTitle.value = "";
    say(ui.summaryMessage, "");
  } else {
    say(ui.micMessage, await errorText(response), "error");
  }
});

ui.uploadForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const file = ui.uploadFile.files[0];
  if (!file) return;
  const body = new FormData();
  body.append("file", file);
  const request = new XMLHttpRequest();
  request.open("POST", "/api/upload");
  request.responseType = "json";
  request.upload.addEventListener("progress", (progress) => {
    if (progress.lengthComputable) {
      ui.uploadProgress.value = (progress.loaded / progress.total) * 100;
    }
  });
  request.addEventListener("load", () => {
    ui.uploadProgress.hidden = true;
    const reply = request.response ?? {};
    if (request.status === 202) {
      state.upload.accepted = true;
      ui.uploadForm.reset();
      if (state.upload.finished) finishUpload();
      else say(ui.uploadMessage, `Captioning ${clock(reply.duration_s)} of audio. Captions appear as each sentence is ready.`);
    } else {
      state.upload = null;
      const reason = typeof reply.detail === "string" ? reply.detail : `Upload failed (${request.status})`;
      say(ui.uploadMessage, reason, "error");
    }
    render();
  });
  request.addEventListener("error", () => {
    state.upload = null;
    ui.uploadProgress.hidden = true;
    say(ui.uploadMessage, "The upload did not reach the Prism server. Check it is still running.", "error");
    render();
  });
  state.upload = { sawLive: false, finished: false, accepted: false };
  ui.uploadProgress.value = 0;
  ui.uploadProgress.hidden = false;
  say(ui.uploadMessage, `Uploading ${file.name}`);
  render();
  request.send(body);
});

ui.refreshSummary.addEventListener("click", async () => {
  say(ui.summaryMessage, "Updating the summary.");
  const response = await fetch("/api/summary/refresh", { method: "POST" });
  if (!response.ok) say(ui.summaryMessage, await errorText(response), "error");
});

ui.copyLink.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(ui.joinUrl.href);
    ui.copyLink.textContent = "Link copied";
  } catch {
    ui.copyLink.textContent = "Copy failed";
  }
  setTimeout(() => (ui.copyLink.textContent = "Copy link"), 2000);
});

ui.scroller.addEventListener("scroll", () => {
  ui.jumpLive.hidden = nearBottom();
});

ui.jumpLive.addEventListener("click", () => keepLatestInView(true));

async function loadJoinDetails() {
  const response = await fetch("/api/join");
  if (!response.ok) return;
  const join = await response.json();
  ui.joinQr.innerHTML = join.qr_svg;
  ui.joinUrl.href = join.url;
  ui.joinUrl.textContent = join.url.replace(/^https?:\/\//, "");
}

async function loadEngines() {
  const response = await fetch("/api/health");
  if (!response.ok) return;
  const health = await response.json();
  ui.engineAsr.textContent = `Whisper ${health.asr_model}`;
  ui.engineSummary.textContent = {
    llm: "Local language model",
    basic: "Basic (language model not running)",
    off: "Turned off",
  }[health.summary_mode];
  ui.engineTranslation.textContent = health.translation ? "Kannada and Hindi" : "Not installed";
  ui.refreshSummary.hidden = health.summary_mode === "off";
}

render();
loadJoinDetails();
loadEngines();
