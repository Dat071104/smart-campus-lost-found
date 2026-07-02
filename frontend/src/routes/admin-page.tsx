import { useQuery } from "@tanstack/react-query";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { getAdminHealth } from "../features/auth/api/auth-api";
import { useAuth } from "../features/auth/auth-context";
import {
  dismissAdminReport,
  fetchAdminReports,
  hideReportedPost,
  restoreReportedPost,
  type AdminReportQueueItem,
} from "../features/admin/api/admin-api";

export function AdminPage() {
  const { t } = useTranslation();
  const auth = useAuth();
  const queryClient = useQueryClient();

  const adminHealthQuery = useQuery({
    queryKey: ["admin", "health", auth.token],
    queryFn: () => getAdminHealth(auth.token!),
    enabled: Boolean(auth.token && auth.currentUser?.role === "admin"),
    retry: false
  });

  const openReportsQuery = useQuery({
    queryKey: ["admin", "reports", "open", auth.token],
    queryFn: () => fetchAdminReports(auth.token!, "open"),
    enabled: Boolean(auth.token && auth.currentUser?.role === "admin" && adminHealthQuery.data),
  });

  const actionedReportsQuery = useQuery({
    queryKey: ["admin", "reports", "actioned", auth.token],
    queryFn: () => fetchAdminReports(auth.token!, "actioned"),
    enabled: Boolean(auth.token && auth.currentUser?.role === "admin" && adminHealthQuery.data),
  });

  const invalidateAdminState = () => {
    queryClient.invalidateQueries({ queryKey: ["admin", "reports"] });
    queryClient.invalidateQueries({ queryKey: ["public-posts"] });
    queryClient.invalidateQueries({ queryKey: ["my-posts"] });
    queryClient.invalidateQueries({ queryKey: ["match-candidates"] });
  };

  const hideMutation = useMutation({
    mutationFn: (reportId: string) => hideReportedPost(reportId, auth.token!),
    onSuccess: () => {
      invalidateAdminState();
      window.alert(t("admin.hideSuccess"));
    },
    onError: () => {
      window.alert(t("auth.errors.request_failed"));
    },
  });

  const restoreMutation = useMutation({
    mutationFn: (reportId: string) => restoreReportedPost(reportId, auth.token!),
    onSuccess: () => {
      invalidateAdminState();
      window.alert(t("admin.restoreSuccess"));
    },
    onError: () => {
      window.alert(t("auth.errors.request_failed"));
    },
  });

  const dismissMutation = useMutation({
    mutationFn: (reportId: string) => dismissAdminReport(reportId, auth.token!),
    onSuccess: () => {
      invalidateAdminState();
      window.alert(t("admin.dismissSuccess"));
    },
    onError: () => {
      window.alert(t("auth.errors.request_failed"));
    },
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

      {auth.currentUser?.role === "admin" && adminHealthQuery.data ? (
        <>
          <AdminReportSection
            title={t("admin.openTitle")}
            emptyKey="admin.emptyOpen"
            isLoading={openReportsQuery.isLoading}
            isError={openReportsQuery.isError}
            reports={openReportsQuery.data ?? []}
            actionKind="hide"
            actionLabelKey="admin.hide"
            secondaryActionKind="dismiss"
            secondaryActionLabelKey="admin.dismiss"
            onAction={(reportId) => hideMutation.mutate(reportId)}
            onSecondaryAction={(reportId) => dismissMutation.mutate(reportId)}
            isActionPending={hideMutation.isPending || dismissMutation.isPending}
          />

          <AdminReportSection
            title={t("admin.actionedTitle")}
            emptyKey="admin.emptyActioned"
            isLoading={actionedReportsQuery.isLoading}
            isError={actionedReportsQuery.isError}
            reports={actionedReportsQuery.data ?? []}
            actionKind="restore"
            actionLabelKey="admin.restore"
            onAction={(reportId) => restoreMutation.mutate(reportId)}
            isActionPending={restoreMutation.isPending}
          />
        </>
      ) : null}
    </section>
  );
}

function AdminReportSection({
  title,
  emptyKey,
  isLoading,
  isError,
  reports,
  actionKind,
  actionLabelKey,
  secondaryActionKind,
  secondaryActionLabelKey,
  onAction,
  onSecondaryAction,
  isActionPending,
}: {
  title: string;
  emptyKey: string;
  isLoading: boolean;
  isError: boolean;
  reports: AdminReportQueueItem[];
  actionKind: "hide" | "restore";
  actionLabelKey: string;
  secondaryActionKind?: "dismiss";
  secondaryActionLabelKey?: string;
  onAction: (reportId: string) => void;
  onSecondaryAction?: (reportId: string) => void;
  isActionPending: boolean;
}) {
  const { t } = useTranslation();

  return (
    <div className="rounded-3xl border border-line bg-panel p-4">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-ink">{title}</h3>
        <span className="text-2xs uppercase tracking-[0.2em] text-slate-400">
          {reports.length}
        </span>
      </div>

      {isLoading ? <p className="mt-4 text-sm text-slate-500">{t("admin.loadingQueue")}</p> : null}
      {isError ? <p className="mt-4 text-sm text-red-500">{t("auth.errors.request_failed")}</p> : null}
      {!isLoading && !isError && reports.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500">{t(emptyKey)}</p>
      ) : null}

      {!isLoading && !isError && reports.length > 0 ? (
        <div className="mt-4 space-y-3">
          {reports.map((report) => (
            <div key={report.id} className="rounded-2xl border border-line bg-surface p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">
                    {t("admin.reason")}: {t(`postDetail.reasons.${report.reason_key}`)}
                  </p>
                  <h4 className="mt-2 text-sm font-semibold text-ink">
                    {report.post.title_public || t(`createPost.step1.categories.${report.post.category}`)}
                  </h4>
                </div>
                <span className="rounded-full bg-slate-100 px-2 py-1 text-2xs font-semibold uppercase text-slate-600">
                  {t(`myPosts.statuses.${report.post.status}`)}
                </span>
              </div>

              {report.post.description_public ? (
                <p className="mt-2 text-sm text-slate-600">{report.post.description_public}</p>
              ) : null}

              <div className="mt-3 grid gap-2 text-2xs text-slate-500 sm:grid-cols-2">
                <p>{t("admin.reporter")}: {report.reporter_user_id.slice(0, 8)}</p>
                <p>{t("admin.reportStatus")}: {report.status}</p>
                <p>{t("postDetail.location")}: {report.post.location_public || "-"}</p>
                <p>{t("admin.reportedAt")}: {new Date(report.created_at).toLocaleString()}</p>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={
                    isActionPending ||
                    (actionKind === "hide" && !report.can_hide) ||
                    (actionKind === "restore" && !report.can_restore)
                  }
                  onClick={() => onAction(report.id)}
                  className="rounded-xl bg-accent px-3 py-2 text-xs font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
                >
                  {t(actionLabelKey)}
                </button>

                {secondaryActionLabelKey && onSecondaryAction ? (
                  <button
                    type="button"
                    disabled={
                      isActionPending ||
                      (secondaryActionKind === "dismiss" && !report.can_dismiss)
                    }
                    onClick={() => onSecondaryAction(report.id)}
                    className="rounded-xl border border-line bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
                  >
                    {t(secondaryActionLabelKey)}
                  </button>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
