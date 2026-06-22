import { useTranslation } from "react-i18next";

import { useHealthQuery } from "../features/system/hooks/use-health-query";

export function FeedPage() {
  const { t } = useTranslation();
  const healthQuery = useHealthQuery();

  let healthText = t("health.loading");
  if (healthQuery.isError) {
    healthText = t("health.offline");
  } else if (healthQuery.data) {
    healthText = t("health.online", { service: healthQuery.data.service });
  }

  return (
    <section className="space-y-4">
      <div className="rounded-3xl border border-line bg-panel p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
          {t("health.title")}
        </p>
        <p className="mt-2 text-sm text-slate-600">{healthText}</p>
      </div>

      <div className="rounded-3xl border border-line bg-panel p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
          {t("common.cardLabel")}
        </p>
        <h2 className="mt-2 text-lg font-semibold">{t("feed.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("feed.description")}</p>
      </div>
    </section>
  );
}
