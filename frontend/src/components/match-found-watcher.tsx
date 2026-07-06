import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../features/auth/auth-context";
import { getNotifications, type NotificationResponse } from "../features/posts/api/posts-api";
import { MatchAlertModal } from "./match-alert-modal";

const SEEN_POPUPS_STORAGE_KEY = "campus-lost-found.seen-match-popups";
const MAX_TRACKED_IDS = 200;

function readSeenIds(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(SEEN_POPUPS_STORAGE_KEY);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

function markSeen(notificationId: string) {
  if (typeof window === "undefined") return;
  const seen = readSeenIds();
  if (seen.includes(notificationId)) return;
  const next = [...seen, notificationId].slice(-MAX_TRACKED_IDS);
  window.localStorage.setItem(SEEN_POPUPS_STORAGE_KEY, JSON.stringify(next));
}

/**
 * Global "you have a new match" popup. Mounted once in the app shell so it
 * fires whenever the user re-enters the app (mount, or the tab regaining
 * focus - react-query's default refetchOnWindowFocus covers that) and an
 * unread match_started notification hasn't been shown as a popup yet.
 */
export function MatchFoundWatcher() {
  const { t } = useTranslation();
  const { token, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [activeNotification, setActiveNotification] = useState<NotificationResponse | null>(null);

  const { data: notifications } = useQuery({
    queryKey: ["notifications", token],
    queryFn: () => getNotifications(token!),
    enabled: Boolean(token) && isAuthenticated,
  });

  useEffect(() => {
    if (!notifications || activeNotification) return;
    const seen = readSeenIds();
    const candidate = notifications.find(
      (notification) =>
        notification.notification_type === "match_started" &&
        notification.read_at === null &&
        !seen.includes(notification.id),
    );
    if (candidate) {
      markSeen(candidate.id);
      setActiveNotification(candidate);
    }
  }, [notifications, activeNotification]);

  if (!activeNotification) return null;

  const rawScore = activeNotification.metadata_json?.score;
  const score = typeof rawScore === "number" ? Math.round(rawScore) : null;
  const message =
    score === null
      ? t("notifications.matchFoundPopup.messageNoScore")
      : t("notifications.matchFoundPopup.message", { score });

  return (
    <MatchAlertModal
      title={t("notifications.matchFoundPopup.title")}
      message={message}
      primaryLabel={t("notifications.matchFoundPopup.cta")}
      onPrimary={() => {
        setActiveNotification(null);
        navigate("/notifications");
      }}
      secondaryLabel={t("notifications.matchFoundPopup.dismiss")}
      onSecondary={() => setActiveNotification(null)}
    />
  );
}
