import { Outlet } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { BottomNav } from "../components/bottom-nav";
import { DraftResumeReminder } from "../components/draft-resume-reminder";
import { LanguageSwitcher } from "../components/language-switcher";
import { MatchFoundWatcher } from "../components/match-found-watcher";

export function LayoutShell() {
  const { t } = useTranslation();

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-md flex-col bg-surface text-ink shadow-shell">
      <header className="border-b border-line bg-panel px-4 py-4">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-1">
            <p className="text-xs uppercase tracking-[0.24em] text-accent">
              {t("shell.badge")}
            </p>
            <h1 className="text-xl font-semibold">{t("shell.title")}</h1>
            <p className="text-sm text-slate-600">{t("shell.subtitle")}</p>
          </div>
          <LanguageSwitcher />
        </div>
      </header>

      <main className="flex-1 px-4 py-4 pb-24">
        <Outlet />
      </main>

      <BottomNav />
      <MatchFoundWatcher />
      <DraftResumeReminder />
    </div>
  );
}
