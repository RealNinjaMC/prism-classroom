const synth = "speechSynthesis" in window ? window.speechSynthesis : null;

export const supported = synth !== null;

export function voicesFor(lang) {
  if (!synth) return [];
  const prefix = lang.toLowerCase();
  return synth
    .getVoices()
    .filter((voice) => voice.lang.toLowerCase().replace("_", "-").startsWith(prefix));
}

export function onVoicesChanged(callback) {
  if (!synth) return;
  synth.addEventListener("voiceschanged", callback);
  callback();
}

export function speak(text, { lang = "en", rate = 1, voiceURI = "", queue = false } = {}) {
  if (!synth || !text) return false;
  const voices = voicesFor(lang);
  const voice = voices.find((v) => v.voiceURI === voiceURI) ?? voices[0];
  if (!voice) return false;
  if (!queue) synth.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = voice;
  utterance.lang = voice.lang;
  utterance.rate = rate;
  synth.speak(utterance);
  return true;
}

export function stop() {
  synth?.cancel();
}
