import { Outlet } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { BottomNav } from "../components/bottom-nav";
import { DraftResumeReminder } from "../components/draft-resume-reminder";
import { LanguageSwitcher } from "../components/language-switcher";
import { MatchFoundWatcher } from "../components/match-found-watcher";

export function LayoutShell() {
  const { t } = useTranslation();

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-shell flex-col bg-surface text-ink shadow-shell md:max-w-desktop">
      <header className="sticky top-0 z-20 border-b border-line bg-panel/95 px-4 py-3.5 backdrop-blur-md">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <p className="ui-kicker">
              {t("shell.badge")}
            </p>
            <h1 className="truncate text-xl font-semibold tracking-tight text-ink">{t("shell.title")}</h1>
            <p className="text-sm leading-snug text-muted">{t("shell.subtitle")}</p>
          </div>
          <LanguageSwitcher />
        </div>
      </header>

      <main className="flex-1 px-4 py-5 pb-28">
        <Outlet />
      </main>

      <BottomNav />
      <MatchFoundWatcher />
      <DraftResumeReminder />
    </div>
  );
}
