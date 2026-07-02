import { useTranslation } from "react-i18next";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate, Navigate } from "react-router-dom";

import { useAuth } from "../features/auth/auth-context";
import {
  getNotifications,
  getUnreadNotificationCount,
  markNotificationRead,
} from "../features/posts/api/posts-api";

export function NotificationsPage() {
  const { t } = useTranslation();
  const { token, isAuthenticated, isLoading: isSessionLoading } = useAuth();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  // All hooks must run unconditionally (Rules of Hooks), so auth-gate via
  // `enabled` rather than an early return before this point.
  const { data: notifications, isLoading } = useQuery({
    queryKey: ["notifications", token],
    queryFn: () => getNotifications(token!),
    enabled: Boolean(token) && isAuthenticated,
  });

  const { data: countData } = useQuery({
    queryKey: ["unread-notifications-count", token],
    queryFn: () => getUnreadNotificationCount(token!),
    enabled: Boolean(token) && isAuthenticated,
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => markNotificationRead(id, token!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications", token] });
      queryClient.invalidateQueries({ queryKey: ["unread-notifications-count", token] });
    },
  });

  // Route protection. Wait for the session check to finish before redirecting,
  // otherwise a valid stored token bounces to /login during the initial
  // isAuthenticated===false render that precedes the /me response.
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  if (!isSessionLoading && !isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  if (isSessionLoading || !isAuthenticated) {
    return null;
  }

  const handleNotificationClick = (notif: any) => {
    if (notif.read_at === null) {
      markReadMutation.mutate(notif.id);
    }
    // Navigate to Chat detail if conversation-related
    if (notif.entity_type === "conversation") {
      navigate(`/chat/${notif.entity_id}`);
    }
  };

  const handleMarkAsRead = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    markReadMutation.mutate(id);
  };

  return (
    <section className="space-y-4">
      {/* Header block */}
      <div className="rounded-3xl border border-line bg-panel p-4 flex justify-between items-center shadow-sm">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
            {t("common.cardLabel")}
          </p>
          <h2 className="mt-2 text-lg font-semibold">{t("notifications.title")}</h2>
          <p className="mt-1 text-sm text-slate-600">
            {t("notifications.unreadBadge")}: {countData?.unread_count ?? 0}
          </p>
        </div>
      </div>

      {/* Notifications list */}
      <div className="space-y-3">
        {isLoading && (
          <div className="text-center py-8 text-sm text-slate-400">
            {t("health.loading")}
          </div>
        )}

        {!isLoading && (!notifications || notifications.length === 0) && (
          <div className="rounded-3xl border border-dashed border-line p-8 text-center text-sm text-slate-400">
            {t("notifications.noNotifications")}
          </div>
        )}

        {!isLoading &&
          notifications &&
          notifications.map((notif) => {
            const isUnread = notif.read_at === null;

            return (
              <div
                key={notif.id}
                onClick={() => handleNotificationClick(notif)}
                className={`rounded-3xl border border-line bg-panel p-4 transition shadow-sm cursor-pointer space-y-2 relative hover:border-accent ${
                  isUnread ? "border-l-4 border-l-accent" : ""
                }`}
              >
                <div className="flex justify-between items-start gap-2">
                  <h3 className="text-xs font-bold text-ink leading-tight">
                    {t(notif.title_key)}
                  </h3>
                  {isUnread && (
                    <button
                      onClick={(e) => handleMarkAsRead(e, notif.id)}
                      className="rounded-full bg-accent/10 hover:bg-accent/25 px-2 py-0.5 text-4xs font-bold text-accent transition"
                    >
                      {t("notifications.markAllRead")}
                    </button>
                  )}
                </div>

                <p className="text-3xs text-slate-600">{t(notif.message_key)}</p>

                <div className="text-4xs text-slate-400 text-right mt-1">
                  {new Date(notif.created_at).toLocaleString()}
                </div>
              </div>
            );
          })}
      </div>
    </section>
  );
}
