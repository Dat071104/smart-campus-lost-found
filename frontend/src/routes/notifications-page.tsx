import { useTranslation } from "react-i18next";

export function NotificationsPage() {
  const { t } = useTranslation();

  return (
    <section className="space-y-3">
      <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
        {t("common.cardLabel")}
      </p>
      <div className="rounded-3xl border border-line bg-panel p-4">
        <h2 className="text-lg font-semibold">{t("notifications.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("notifications.description")}</p>
      </div>
    </section>
  );
}
