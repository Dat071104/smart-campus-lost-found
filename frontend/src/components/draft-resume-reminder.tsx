import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../features/auth/auth-context";
import {
  clearDraftResume,
  isDraftReminderDismissed,
  loadDraftResume,
  markDraftReminderDismissed,
  type DraftResumeRecord,
} from "../features/posts/utils/draft-local-resume";

/**
 * Stage H3 — browser/device-local draft-return reminder.
 *
 * Not a server Notification. Dedupe by saved draft revision + current session.
 * Suppressed on /create-post where the form shows the opt-in restore banner.
 */
export function DraftResumeReminder() {
  const { t } = useTranslation();
  const { currentUser, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [record, setRecord] = useState<DraftResumeRecord | null>(null);

  useEffect(() => {
    if (!isAuthenticated || !currentUser?.id) {
      setRecord(null);
      return;
    }
    // Create-post owns the restore UX (H2); avoid double prompts.
    if (location.pathname.startsWith("/create-post")) {
      setRecord(null);
      return;
    }
    const loaded = loadDraftResume(currentUser.id);
    if (!loaded) {
      setRecord(null);
      return;
    }
    if (isDraftReminderDismissed(currentUser.id, loaded.revision)) {
      setRecord(null);
      return;
    }
    setRecord(loaded);
  }, [isAuthenticated, currentUser?.id, location.pathname]);

  if (!record || !currentUser?.id) {
    return null;
  }

  const handleResume = () => {
    markDraftReminderDismissed(currentUser.id, record.revision);
    setRecord(null);
    navigate("/create-post?resume=1");
  };

  const handleDismiss = () => {
    markDraftReminderDismissed(currentUser.id, record.revision);
    setRecord(null);
  };

  const handleDiscard = () => {
    clearDraftResume(currentUser.id);
    markDraftReminderDismissed(currentUser.id, record.revision);
    setRecord(null);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4"
      data-testid="draft-resume-reminder"
      role="dialog"
      aria-modal="true"
      aria-labelledby="draft-resume-reminder-title"
    >
      <div className="w-full max-w-sm space-y-4 rounded-2xl border border-line bg-panel p-5 shadow-lg">
        <h3 id="draft-resume-reminder-title" className="text-lg font-semibold text-accent">
          {t("draftResume.reminder.title")}
        </h3>
        <p className="text-sm text-ink/80">{t("draftResume.reminder.message")}</p>
        <p className="text-xs text-ink/50">{t("draftResume.reminder.localOnly")}</p>
        <div className="flex flex-col gap-2">
          <button
            type="button"
            onClick={handleResume}
            className="w-full rounded-full bg-accent py-2 text-sm font-medium text-white"
            data-testid="draft-resume-resume"
          >
            {t("draftResume.reminder.resume")}
          </button>
          <button
            type="button"
            onClick={handleDismiss}
            className="w-full rounded-full border border-line bg-white py-2 text-sm font-medium text-ink"
            data-testid="draft-resume-dismiss"
          >
            {t("draftResume.reminder.dismiss")}
          </button>
          <button
            type="button"
            onClick={handleDiscard}
            className="w-full py-1 text-sm text-ink/60 underline"
            data-testid="draft-resume-discard"
          >
            {t("draftResume.reminder.discard")}
          </button>
        </div>
      </div>
    </div>
  );
}
