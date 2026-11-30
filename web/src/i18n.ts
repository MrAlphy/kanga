import en from "./locales/en";

export interface UiLanguage { code: string; native: string; english: string; rtl?: boolean }

/** Interface languages. English is built in; the others load on demand. */
export const UI_LANGUAGES: UiLanguage[] = [
  { code: "en", native: "English", english: "English" },
  { code: "tr", native: "Türkçe", english: "Turkish" },
  { code: "de", native: "Deutsch", english: "German" },
  { code: "fr", native: "Français", english: "French" },
  { code: "es", native: "Español", english: "Spanish" },
  { code: "pt", native: "Português", english: "Portuguese" },
  { code: "it", native: "Italiano", english: "Italian" },
  { code: "nl", native: "Nederlands", english: "Dutch" },
  { code: "pl", native: "Polski", english: "Polish" },
  { code: "cs", native: "Čeština", english: "Czech" },
  { code: "ro", native: "Română", english: "Romanian" },
  { code: "hu", native: "Magyar", english: "Hungarian" },
  { code: "el", native: "Ελληνικά", english: "Greek" },
  { code: "sv", native: "Svenska", english: "Swedish" },
  { code: "da", native: "Dansk", english: "Danish" },
  { code: "fi", native: "Suomi", english: "Finnish" },
  { code: "nb", native: "Norsk bokmål", english: "Norwegian" },
  { code: "ru", native: "Русский", english: "Russian" },
  { code: "uk", native: "Українська", english: "Ukrainian" },
  { code: "az", native: "Azərbaycan", english: "Azerbaijani" },
  { code: "ar", native: "العربية", english: "Arabic", rtl: true },
  { code: "fa", native: "فارسی", english: "Persian", rtl: true },
  { code: "he", native: "עברית", english: "Hebrew", rtl: true },
  { code: "ur", native: "اردو", english: "Urdu", rtl: true },
  { code: "hi", native: "हिन्दी", english: "Hindi" },
  { code: "bn", native: "বাংলা", english: "Bengali" },
  { code: "id", native: "Bahasa Indonesia", english: "Indonesian" },
  { code: "ms", native: "Bahasa Melayu", english: "Malay" },
  { code: "vi", native: "Tiếng Việt", english: "Vietnamese" },
  { code: "th", native: "ไทย", english: "Thai" },
  { code: "ja", native: "日本語", english: "Japanese" },
  { code: "ko", native: "한국어", english: "Korean" },
  { code: "zh", native: "简体中文", english: "Chinese (Simplified)" },
  { code: "zh-TW", native: "繁體中文", english: "Chinese (Traditional)" },
];

/** Languages the translation bridge can target (model side and user side). */
export const BRIDGE_LANGUAGES = ["en", "tr", "de", "fr", "es", "pt", "it", "nl", "pl", "cs", "ro", "hu", "el", "sv", "da",
  "fi", "nb", "ru", "uk", "az", "ar", "fa", "he", "ur", "hi", "bn", "id", "ms", "vi", "th", "ja", "ko", "zh"];

const loaders = import.meta.glob<{ default: Record<string, string> }>("./locales/*.ts");
const dictionaries: Record<string, Record<string, string>> = { en };

const fileOf = (code: string) => `./locales/${code.replace("-", "_")}.ts`;

export function isSupported(code: string): boolean {
  return UI_LANGUAGES.some((l) => l.code === code);
}

export function isRtl(code: string): boolean {
  return Boolean(UI_LANGUAGES.find((l) => l.code === code)?.rtl);
}

/** Load a language's strings (cached). Resolves to the code that is now usable. */
export async function loadLanguage(code: string): Promise<string> {
  if (!isSupported(code)) return "en";
  if (dictionaries[code]) return code;
  const loader = loaders[fileOf(code)];
  if (!loader) return "en";
  try {
    dictionaries[code] = (await loader()).default;
    return code;
  } catch {
    return "en";
  }
}

export function translate(lang: string, key: string, params?: Record<string, unknown>): string {
  const dict = dictionaries[lang] ?? en;
  let text = dict[key] ?? en[key];
  if (text === undefined) {
    if (key.startsWith("error.")) text = dict["error.generic"] ?? en["error.generic"];
    else return key;
  }
  if (params) for (const [name, value] of Object.entries(params)) text = text.split(`{${name}}`).join(String(value));
  return text;
}

export function languageName(code: string, ui: string): string {
  try {
    return new Intl.DisplayNames([ui], { type: "language" }).of(code) ?? code;
  } catch {
    return code;
  }
}
