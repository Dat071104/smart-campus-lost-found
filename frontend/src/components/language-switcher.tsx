import { useTranslation } from "react-i18next";

import { useAuth } from "../features/auth/auth-context";

const locales = ["vi", "en"] as const;

export function LanguageSwitcher() {
  const { i18n, t } = useTranslation();
  const auth = useAuth();

  return (
    <div className="flex items-center gap-2 rounded-full border border-line bg-surface px-2 py-1">
      <span className="text-xs text-slate-500">{t("language.label")}</span>
      <div className="flex gap-1">
        {locales.map((locale) => {
          const isActive = i18n.resolvedLanguage === locale;

          return (
            <button
              key={locale}
              type="button"
              onClick={() => void auth.changeLocale(locale)}
              className={[
                "rounded-full px-3 py-1 text-xs font-semibold uppercase transition",
                isActive ? "bg-accent text-white" : "bg-transparent text-slate-600"
              ].join(" ")}
              aria-pressed={isActive}
            >
              {t(`language.${locale}`)}
            </button>
          );
        })}
      </div>
    </div>
  );
}
