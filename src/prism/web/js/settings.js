const STORAGE_KEY = "prism.settings.v1";

export const THEMES = ["light", "dark", "contrast", "cream"];
export const LANGUAGES = ["en", "kan_Knda", "hin_Deva"];
export const WIDTHS = { narrow: "34rem", medium: "46rem", full: "none" };

export const DEFAULTS = Object.freeze({
  fontSize: 22,
  lineHeight: 1.6,
  width: "medium",
  theme: "light",
  dyslexiaFont: false,
  autoRead: false,
  voiceURI: "",
  rate: 1,
  language: "en",
  level: "simple",
});

const LIMITS = {
  fontSize: [16, 48],
  lineHeight: [1.3, 2.2],
  rate: [0.5, 2],
};

function clamp(value, [low, high], fallback) {
  const number = Number(value);
  return Number.isFinite(number) ? Math.min(high, Math.max(low, number)) : fallback;
}

function oneOf(value, allowed, fallback) {
  return allowed.includes(value) ? value : fallback;
}

export function normalise(raw) {
  const s = { ...DEFAULTS, ...(raw && typeof raw === "object" ? raw : {}) };
  return {
    fontSize: clamp(s.fontSize, LIMITS.fontSize, DEFAULTS.fontSize),
    lineHeight: clamp(s.lineHeight, LIMITS.lineHeight, DEFAULTS.lineHeight),
    width: oneOf(s.width, Object.keys(WIDTHS), DEFAULTS.width),
    theme: oneOf(s.theme, THEMES, DEFAULTS.theme),
    dyslexiaFont: Boolean(s.dyslexiaFont),
    autoRead: Boolean(s.autoRead),
    voiceURI: typeof s.voiceURI === "string" ? s.voiceURI : "",
    rate: clamp(s.rate, LIMITS.rate, DEFAULTS.rate),
    language: oneOf(s.language, LANGUAGES, DEFAULTS.language),
    level: oneOf(s.level, ["simple", "standard"], DEFAULTS.level),
  };
}

export function loadSettings() {
  try {
    return normalise(JSON.parse(localStorage.getItem(STORAGE_KEY)));
  } catch {
    return normalise(null);
  }
}

export function saveSettings(settings) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  } catch {
    return false;
  }
  return true;
}

export function applySettings(settings) {
  const root = document.documentElement;
  root.dataset.theme = settings.theme;
  root.style.setProperty("--reading-size", `${settings.fontSize}px`);
  root.style.setProperty("--reading-leading", String(settings.lineHeight));
  root.style.setProperty("--reading-measure", WIDTHS[settings.width]);
  root.classList.toggle("dyslexia-font", settings.dyslexiaFont);
}
