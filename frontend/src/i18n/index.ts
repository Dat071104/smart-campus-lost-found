import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import enCommon from "./locales/en/common.json";
import viCommon from "./locales/vi/common.json";

const STORAGE_KEY = "campus-lost-found.locale";

function getInitialLocale() {
  if (typeof window === "undefined") {
    return "vi";
  }

  const storedLocale = window.localStorage.getItem(STORAGE_KEY);
  if (storedLocale === "vi" || storedLocale === "en") {
    return storedLocale;
  }

  return window.navigator.language.toLowerCase().startsWith("vi") ? "vi" : "en";
}

void i18n.use(initReactI18next).init({
  resources: {
    en: {
      translation: enCommon
    },
    vi: {
      translation: viCommon
    }
  },
  lng: getInitialLocale(),
  fallbackLng: "vi",
  interpolation: {
    escapeValue: false
  }
});

export async function setLocale(locale: "vi" | "en") {
  await i18n.changeLanguage(locale);
  if (typeof window !== "undefined") {
    window.localStorage.setItem(STORAGE_KEY, locale);
  }
}

export default i18n;
