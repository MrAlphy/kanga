import en from "./locales/en";
import tr from "./locales/tr";

export const LANGUAGES: Record<string, { label: string; dict: Record<string, string> }> = {
  tr: { label: "Türkçe", dict: tr },
  en: { label: "English", dict: en },
};

/** Languages the translation bridge can target (model side and user side). */
export const BRIDGE_LANGUAGES = ["tr", "en", "de", "fr", "es", "it", "pt", "ru", "ar", "fa", "ja", "ko", "zh", "nl", "pl", "uk", "az", "hi", "id", "sv"];

export function detectLanguage(): string {
  const code = (navigator.language || "en").slice(0, 2).toLowerCase();
  return code in LANGUAGES ? code : "en";
}

export function translate(lang: string, key: string, params?: Record<string, unknown>): string {
  const dict = LANGUAGES[lang]?.dict ?? en;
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
