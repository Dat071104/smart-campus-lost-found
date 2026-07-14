import { useTranslation } from "react-i18next";

import { useAuth } from "../features/auth/auth-context";

const locales = ["vi", "en"] as const;

export function LanguageSwitcher() {
  const { i18n, t } = useTranslation();
  const auth = useAuth();

  return (
    <div className="flex shrink-0 items-center gap-1 rounded-full border border-line bg-surface p-1">
        {locales.map((locale) => {
          const isActive = i18n.resolvedLanguage === locale;

          return (
            <button
              key={locale}
              type="button"
              onClick={() => void auth.changeLocale(locale)}
              className={[
                "min-h-8 min-w-9 rounded-full px-2.5 py-1 text-xs font-semibold uppercase transition",
                isActive ? "bg-navy text-white shadow-sm" : "bg-transparent text-muted hover:text-ink"
              ].join(" ")}
              aria-pressed={isActive}
            >
              {t(`language.${locale}`)}
            </button>
          );
        })}
    </div>
  );
}
