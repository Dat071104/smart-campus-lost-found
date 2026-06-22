import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { getAdminHealth } from "../features/auth/api/auth-api";
import { useAuth } from "../features/auth/auth-context";

export function AdminPage() {
  const { t } = useTranslation();
  const auth = useAuth();

  const adminHealthQuery = useQuery({
    queryKey: ["admin", "health", auth.token],
    queryFn: () => getAdminHealth(auth.token!),
    enabled: Boolean(auth.token && auth.currentUser?.role === "admin"),
    retry: false
  });

  let bodyKey = "admin.locked";
  if (auth.currentUser?.role === "admin" && adminHealthQuery.data) {
    bodyKey = "admin.ready";
  } else if (auth.isLoading || adminHealthQuery.isLoading) {
    bodyKey = "admin.loading";
  }

  return (
    <section className="space-y-4">
      <div className="rounded-3xl border border-line bg-panel p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
          {t("common.cardLabel")}
        </p>
        <h2 className="mt-2 text-lg font-semibold">{t("admin.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("admin.description")}</p>
      </div>

      <div className="rounded-3xl border border-line bg-panel p-4 text-sm text-slate-600">
        <p>{t(bodyKey)}</p>
      </div>
    </section>
  );
}
