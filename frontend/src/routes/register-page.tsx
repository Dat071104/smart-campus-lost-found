import { useTranslation } from "react-i18next";

import { AuthForm } from "../features/auth/components/auth-form";

export function RegisterPage() {
  const { t } = useTranslation();

  return (
    <section className="space-y-4">
      <div className="rounded-3xl border border-line bg-panel p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
          {t("common.cardLabel")}
        </p>
        <h2 className="mt-2 text-lg font-semibold">{t("auth.register.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("auth.register.description")}</p>
      </div>

      <div className="rounded-3xl border border-line bg-panel p-4">
        <AuthForm mode="register" />
      </div>
    </section>
  );
}
