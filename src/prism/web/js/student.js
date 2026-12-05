import { connect } from "./socket.js";
import { clock, errorText } from "./format.js";
import { applySettings, loadSettings, saveSettings } from "./settings.js";
import * as speech from "./speech.js";

const NEAR_BOTTOM_PX = 80;
const CONFUSED_COOLDOWN_MS = 10000;
const TOAST_MS = 4000;
const SPEECH_LANG = { en: "en", kan_Knda: "kn", hin_Deva: "hi" };
const LANGUAGE_NAME = { en: "English", kan_Knda: "Kannada", hin_Deva: "Hindi" };

const $ = (id) => document.getElementById(id);
const ui = {
  title: $("lecture-title"),
  liveState: $("live-state"),
  connection: $("connection"),
  tabs: [...document.querySelectorAll('[role="tab"]')],
  waiting: $("waiting"),
  captions: $("captions"),
  partial: $("partial"),
  jumpLive: $("jump-live"),
  summaryEmpty: $("summary-empty"),
  summaryBody: $("summary-body"),
  summaryBadge: $("summary-badge"),
  summaryText: $("summary-text"),
  keyPoints: $("key-points"),
  readSummary: $("read-summary"),
  glossaryEmpty: $("glossary-empty"),
  glossary: $("glossary"),
  confused: $("confused"),
  autoRead: $("auto-read"),
  toast: $("toast"),
  settingsButton: $("open-settings"),
  settings: $("settings"),
  form: document.querySelector("#settings form"),
  fontSizeValue: $("font-size-value"),
  lineHeightValue: $("line-height-value"),
  rateValue: $("rate-value"),
  voice: $("voice"),
  voiceMessage: $("voice-message"),
  language: $("language"),
  languageMessage: $("language-message"),
};

const state = {
  settings: loadSettings(),
  captions: [],
  summary: null,
  live: false,
  translationReady: false,
  translations: new Map(),
  translationQueue: Promise.resolve(),
  toastTimer: 0,
};

const SPEAKER_ICON =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 9v6h4l5 4V5L7 9H3Zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4ZM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6Z"/></svg>';

function toast(text) {
  ui.toast.textContent = text;
  ui.toast.dataset.shown = "";
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => delete ui.toast.dataset.shown, TOAST_MS);
}

function language() {
  return state.translationReady ? state.settings.language : "en";
}

function translated(text) {
  const target = language();
  if (target === "en" || !text) return Promise.resolve(text);
  const key = `${target}\n${text}`;
  if (!state.translations.has(key)) {
    const request = state.translationQueue.then(() => requestTranslation(text, target));
    state.translationQueue = request.catch(() => {});
    state.translations.set(key, request);
    request.catch(() => state.translations.delete(key));
  }
  return state.translations.get(key);
}

async function requestTranslation(text, target) {
  const response = await fetch("/api/translate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, target }),
  });
  if (!response.ok) throw new Error(await errorText(response));
  return (await response.json()).text;
}

let showRequests = 0;

function show(element, text, lang) {
  const request = String(++showRequests);
  element.dataset.request = request;
  const current = () => element.dataset.request === request;
  return translated(text).then(
    (result) => {
      if (!current()) return result;
      element.textContent = result;
      element.lang = lang === "en" ? "en" : SPEECH_LANG[lang];
      return result;
    },
    () => {
      if (!current()) return text;
      element.textContent = text;
      element.lang = "en";
      return text;
    },
  );
}

function readAloud(text, { queue = false } = {}) {
  const lang = SPEECH_LANG[language()];
  const spoken = speech.speak(text, {
    lang,
    rate: state.settings.rate,
    voiceURI: state.settings.voiceURI,
    queue,
  });
  if (!spoken && !queue) {
    toast(
      speech.supported
        ? `This device has no ${LANGUAGE_NAME[language()]} voice for reading aloud.`
        : "This browser cannot read text aloud.",
    );
  }
  return spoken;
}

function speakButton(label, getText) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "speak";
  button.innerHTML = SPEAKER_ICON;
  button.setAttribute("aria-label", label);
  button.addEventListener("click", () => readAloud(getText()));
  return button;
}

function nearBottom() {
  const page = document.scrollingElement;
  return page.scrollHeight - page.scrollTop - page.clientHeight < NEAR_BOTTOM_PX;
}

function captionsVisible() {
  return !$("panel-captions").hidden;
}

function keepLatestInView(follow) {
  if (follow && captionsVisible()) {
    window.scrollTo({ top: document.scrollingElement.scrollHeight });
  }
  ui.jumpLive.hidden = !captionsVisible() || nearBottom() || state.captions.length === 0;
}

function captionItem(caption) {
  const item = document.createElement("li");
  item.className = "caption";
  const body = document.createElement("div");
  const time = document.createElement("time");
  time.textContent = clock(caption.start);
  const text = document.createElement("p");
  text.className = "caption-text";
  text.textContent = caption.text;
  body.append(time, text);
  item.append(body, speakButton(`Read the caption at ${clock(caption.start)} aloud`, () => text.textContent));
  if (language() !== "en") {
    item.dataset.pending = "";
    show(text, caption.text, language()).then(() => delete item.dataset.pending);
  }
  return item;
}

function renderCaptions() {
  ui.captions.replaceChildren(...state.captions.map(captionItem));
  renderWaiting();
}

function renderWaiting() {
  ui.waiting.hidden = state.captions.length > 0 || ui.partial.textContent !== "";
}

function addCaption(caption) {
  const last = state.captions.at(-1);
  if (last && caption.id <= last.id) return;
  const follow = nearBottom();
  state.captions.push(caption);
  const item = captionItem(caption);
  ui.captions.append(item);
  ui.partial.textContent = "";
  renderWaiting();
  keepLatestInView(follow);
  if (state.settings.autoRead) {
    translated(caption.text).then(
      (text) => readAloud(text, { queue: true }),
      () => readAloud(caption.text, { queue: true }),
    );
  }
}

function setPartial(text) {
  const follow = nearBottom();
  ui.partial.textContent = text;
  renderWaiting();
  keepLatestInView(follow);
}

function renderStatus(status) {
  state.live = status.live;
  ui.title.textContent = status.title;
  document.title = `${status.title} | Prism`;
  const mode = status.live ? "live" : state.captions.length ? "paused" : "waiting";
  ui.liveState.dataset.state = mode;
  ui.liveState.textContent = { live: "Live now", paused: "Not live right now", waiting: "Waiting to start" }[mode];
}

function markFresh(tabId) {
  const tab = $(tabId);
  if (tab.getAttribute("aria-selected") !== "true") tab.querySelector(".fresh").hidden = false;
}

const SUMMARY_SOURCE = {
  llm: "Written by AI from the captions. It can leave things out, so check anything important with your teacher.",
  basic: "Basic summary: the most important sentences, picked out of the lecture.",
};

function renderSummary() {
  const summary = state.summary;
  const hasSummary = Boolean(summary && (summary.key_points.length || summary.simple || summary.standard));
  ui.summaryEmpty.hidden = hasSummary;
  ui.summaryBody.hidden = !hasSummary;
  const terms = summary?.terms ?? [];
  ui.glossaryEmpty.hidden = terms.length > 0;
  ui.glossary.replaceChildren(...terms.map(glossaryEntry));
  if (!hasSummary) return;
  ui.summaryBadge.textContent = SUMMARY_SOURCE[summary.mode] ?? SUMMARY_SOURCE.basic;
  const explanation = summary[state.settings.level] || summary.simple || summary.standard;
  const lang = language();
  show(ui.summaryText, explanation, lang);
  ui.keyPoints.replaceChildren(
    ...summary.key_points.map((point) => {
      const item = document.createElement("li");
      item.textContent = point;
      show(item, point, lang);
      return item;
    }),
  );
}

function glossaryEntry(term) {
  const entry = document.createElement("div");
  const name = document.createElement("dt");
  name.textContent = term.term;
  name.lang = "en";
  const meaning = document.createElement("dd");
  if (term.meaning) show(meaning, term.meaning, language());
  else meaning.textContent = "A key word from this lecture.";
  const spoken = () => (term.meaning ? `${term.term}. ${meaning.textContent}` : term.term);
  entry.append(name, meaning, speakButton(`Read ${term.term} aloud`, spoken));
  return entry;
}

function setSummary(summary) {
  state.summary = summary;
  renderSummary();
  if (summary) {
    markFresh("tab-summary");
    if (summary.terms.length) markFresh("tab-glossary");
  }
}

function renderHistory(history) {
  state.captions = history.segments;
  ui.partial.textContent = "";
  renderCaptions();
  state.summary = history.summary;
  renderSummary();
  renderStatus(history.status);
  keepLatestInView(true);
}

const feed = connect("/ws/student", {
  onMessage(message) {
    if (message.type === "history") renderHistory(message);
    else if (message.type === "caption") addCaption(message);
    else if (message.type === "partial") setPartial(message.text);
    else if (message.type === "status") renderStatus(message);
    else if (message.type === "summary") setSummary(message);
  },
  onStatus(status) {
    ui.connection.hidden = status === "open";
    ui.connection.textContent = "Lost contact with the classroom. Reconnecting.";
  },
});

function selectTab(tab, { focus = false } = {}) {
  for (const other of ui.tabs) {
    const selected = other === tab;
    other.setAttribute("aria-selected", String(selected));
    other.tabIndex = selected ? 0 : -1;
    $(other.getAttribute("aria-controls")).hidden = !selected;
  }
  tab.querySelector(".fresh")?.setAttribute("hidden", "");
  if (focus) tab.focus();
  window.scrollTo({ top: 0 });
  if (tab.id === "tab-captions") keepLatestInView(true);
  else ui.jumpLive.hidden = true;
}

ui.tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => selectTab(tab));
  tab.addEventListener("keydown", (event) => {
    const last = ui.tabs.length - 1;
    const next = {
      ArrowRight: index === last ? 0 : index + 1,
      ArrowLeft: index === 0 ? last : index - 1,
      Home: 0,
      End: last,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    selectTab(ui.tabs[next], { focus: true });
  });
});

window.addEventListener("scroll", () => {
  if (captionsVisible()) ui.jumpLive.hidden = nearBottom() || state.captions.length === 0;
}, { passive: true });

ui.jumpLive.addEventListener("click", () => keepLatestInView(true));

ui.confused.addEventListener("click", () => {
  if (!feed.send({ type: "confused" })) {
    toast("Not connected right now. Try again in a moment.");
    return;
  }
  toast("Sent. Your teacher sees that a moment was unclear.");
  ui.confused.disabled = true;
  setTimeout(() => (ui.confused.disabled = false), CONFUSED_COOLDOWN_MS);
});

ui.autoRead.addEventListener("click", () => {
  update({ autoRead: !state.settings.autoRead });
  if (state.settings.autoRead) {
    if (readAloud("Reading new captions aloud.")) toast("New captions will be read aloud.");
    else update({ autoRead: false });
  } else {
    speech.stop();
  }
});

ui.readSummary.addEventListener("click", () => {
  const points = [...ui.keyPoints.children].map((item) => item.textContent);
  readAloud([ui.summaryText.textContent, ...points].filter(Boolean).join(" "));
});

ui.settingsButton.addEventListener("click", () => ui.settings.showModal());

ui.form.addEventListener("input", (event) => {
  const field = event.target;
  if (!field.name) return;
  const value = field.type === "checkbox" ? field.checked : field.type === "range" ? Number(field.value) : field.value;
  update({ [field.name]: value });
});

for (const radio of document.querySelectorAll('input[name="level"]')) {
  radio.addEventListener("change", () => update({ level: radio.value }));
}

function update(changes) {
  const before = state.settings;
  state.settings = { ...before, ...changes };
  saveSettings(state.settings);
  applySettings(state.settings);
  syncControls();
  if (changes.language !== undefined && changes.language !== before.language) {
    speech.stop();
    renderVoices();
    renderCaptions();
    renderSummary();
  } else if (changes.level !== undefined) {
    renderSummary();
  }
}

function syncControls() {
  const s = state.settings;
  for (const field of ui.form.elements) {
    if (!field.name || !(field.name in s)) continue;
    if (field.type === "radio") field.checked = field.value === String(s[field.name]);
    else if (field.type === "checkbox") field.checked = s[field.name];
    else if (field.tagName !== "SELECT" || [...field.options].some((o) => o.value === s[field.name])) {
      field.value = String(s[field.name]);
    }
  }
  for (const radio of document.querySelectorAll('input[name="level"]')) {
    radio.checked = radio.value === s.level;
  }
  ui.fontSizeValue.textContent = `${s.fontSize} px`;
  ui.lineHeightValue.textContent = s.lineHeight.toFixed(1);
  ui.rateValue.textContent = `${s.rate.toFixed(1)}×`;
  ui.autoRead.setAttribute("aria-pressed", String(s.autoRead));
}

function renderVoices() {
  const lang = language();
  const voices = speech.voicesFor(SPEECH_LANG[lang]);
  if (!speech.supported) {
    ui.voice.replaceChildren(new Option("Not available", ""));
    ui.voice.disabled = true;
    ui.voiceMessage.textContent = "This browser cannot read text aloud.";
    return;
  }
  ui.voice.disabled = voices.length === 0;
  ui.voice.replaceChildren(
    ...(voices.length
      ? voices.map((voice) => new Option(`${voice.name} (${voice.lang})`, voice.voiceURI))
      : [new Option(`No ${LANGUAGE_NAME[lang]} voice`, "")]),
  );
  ui.voiceMessage.textContent = voices.length
    ? ""
    : `This device has no ${LANGUAGE_NAME[lang]} voice. Add one in the device's speech settings to hear ${LANGUAGE_NAME[lang]} aloud.`;
  if (voices.some((voice) => voice.voiceURI === state.settings.voiceURI)) {
    ui.voice.value = state.settings.voiceURI;
  }
}

async function loadTranslation() {
  try {
    const response = await fetch("/api/health");
    state.translationReady = response.ok && (await response.json()).translation === true;
  } catch {
    state.translationReady = false;
  }
  ui.language.disabled = !state.translationReady;
  ui.languageMessage.textContent = state.translationReady
    ? "Translations are made on the classroom computer and may contain mistakes."
    : "Translation is not installed on the classroom computer, so the lecture is shown in English.";
  if (state.translationReady && state.settings.language !== "en") {
    renderVoices();
    renderCaptions();
    renderSummary();
  }
}

applySettings(state.settings);
syncControls();
speech.onVoicesChanged(renderVoices);
loadTranslation();
