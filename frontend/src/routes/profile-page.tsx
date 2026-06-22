import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { useAuth } from "../features/auth/auth-context";

export function ProfilePage() {
  const { t } = useTranslation();
  const auth = useAuth();

  return (
    <section className="space-y-4">
      <div className="rounded-3xl border border-line bg-panel p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
          {t("common.cardLabel")}
        </p>
        <h2 className="mt-2 text-lg font-semibold">{t("profile.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("profile.description")}</p>
      </div>

      <div className="rounded-3xl border border-line bg-panel p-4">
        {auth.currentUser ? (
          <div className="space-y-4 text-sm text-slate-600">
            <div>
              <p className="font-medium text-ink">{t("profile.account.email")}</p>
              <p>{auth.currentUser.email}</p>
            </div>
            <div>
              <p className="font-medium text-ink">{t("profile.account.role")}</p>
              <p>{t(`profile.roles.${auth.currentUser.role}`)}</p>
            </div>
            <div>
              <p className="font-medium text-ink">{t("profile.account.locale")}</p>
              <p>{t(`language.${auth.currentUser.locale}`)}</p>
            </div>
            <button
              type="button"
              onClick={auth.logout}
              className="w-full rounded-2xl border border-line px-4 py-3 font-semibold text-ink"
            >
              {t("profile.logout")}
            </button>
          </div>
        ) : (
          <div className="space-y-4 text-sm text-slate-600">
            <p>{t("profile.guest")}</p>
            <div className="grid grid-cols-2 gap-3">
              <Link className="rounded-2xl bg-accent px-4 py-3 text-center font-semibold text-white" to="/login">
                {t("auth.login.title")}
              </Link>
              <Link className="rounded-2xl border border-line px-4 py-3 text-center font-semibold text-ink" to="/register">
                {t("auth.register.title")}
              </Link>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
