import { useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useQuery, useMutation } from "@tanstack/react-query";

import { useAuth } from "../features/auth/auth-context";
import { fetchPublicPostDetail, getImageUrl, reportPost } from "../features/posts/api/posts-api";

export function PostDetailPage() {
  const { postId } = useParams<{ postId: string }>();
  const { t } = useTranslation();
  const { token, isAuthenticated } = useAuth();

  const [isReportModalOpen, setIsReportModalOpen] = useState(false);
  const [reportReason, setReportReason] = useState("spam");
  const [reportMessage, setReportMessage] = useState<string | null>(null);

  // Fetch post details
  const { data: post, isLoading, isError } = useQuery({
    queryKey: ["public-post-detail", postId],
    queryFn: () => fetchPublicPostDetail(postId!),
    enabled: Boolean(postId),
  });

  // Report post mutation
  const reportMutation = useMutation({
    mutationFn: (reasonKey: string) => reportPost(postId!, reasonKey, token!),
    onSuccess: () => {
      setReportMessage(t("postDetail.reportSuccess"));
      setIsReportModalOpen(false);
    },
    onError: () => {
      setReportMessage(t("postDetail.reportError"));
    },
  });

  const handleReportSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    reportMutation.mutate(reportReason);
  };

  if (isLoading) {
    return (
      <div className="text-center py-16 text-sm text-slate-400">
        {t("health.loading")}
      </div>
    );
  }

  if (isError || !post) {
    return (
      <div className="rounded-3xl border border-line bg-panel p-6 text-center space-y-4">
        <p className="text-sm text-red-500">{t("auth.errors.request_failed")}</p>
        <Link
          to="/feed"
          className="inline-block rounded-2xl bg-accent px-4 py-2 text-xs font-semibold text-white hover:opacity-90"
        >
          {t("nav.feed")}
        </Link>
      </div>
    );
  }

  return (
    <section className="space-y-4">
      {/* Back button */}
      <Link
        to="/feed"
        className="inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline"
      >
        &larr; {t("nav.feed")}
      </Link>

      {/* Main post details */}
      <div className="rounded-3xl border border-line bg-panel p-4 space-y-4">
        <div className="flex items-center justify-between">
          <span
            className={`inline-block rounded-full px-2 py-0.5 text-2xs font-semibold uppercase tracking-wider ${
              post.post_type === "lost" ? "bg-rose-50 text-rose-600" : "bg-emerald-50 text-emerald-600"
            }`}
          >
            {post.post_type === "lost" ? t("postDetail.lost") : t("postDetail.found")}
          </span>
          <span className="text-3xs text-slate-400">
            {t("postDetail.createdAt")}: {new Date(post.created_at).toLocaleDateString()}
          </span>
        </div>

        <h2 className="text-lg font-bold text-ink leading-snug">{post.title_public}</h2>

        {post.public_image_ids.length > 0 && (
          <div className="grid gap-3 sm:grid-cols-2">
            {post.public_image_ids.map((imageId) => (
              <PostDetailImage key={imageId} imageId={imageId} alt={post.title_public} />
            ))}
          </div>
        )}

        <div className="space-y-3 pt-2 text-sm text-slate-700">
          {post.description_public && (
            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1">
                {t("postDetail.description")}
              </p>
              <p className="whitespace-pre-wrap rounded-2xl bg-surface p-3 border border-line text-ink">
                {post.description_public}
              </p>
            </div>
          )}

          {post.location_public && (
            <div className="flex items-start gap-2 bg-surface p-3 rounded-2xl border border-line">
              <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider min-w-[70px]">
                {t("postDetail.location")}
              </div>
              <div className="text-ink">{post.location_public}</div>
            </div>
          )}

          {(post.event_time_start || post.event_time_end) && (
            <div className="flex flex-col gap-1 bg-surface p-3 rounded-2xl border border-line">
              <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                {t("postDetail.date")}
              </span>
              <div className="text-xs text-slate-600">
                {post.event_time_start && (
                  <div>
                    <span className="font-medium">{t("createPost.step3.reviewTimeStart")}: </span>
                    {new Date(post.event_time_start).toLocaleString()}
                  </div>
                )}
                {post.event_time_end && (
                  <div className="mt-0.5">
                    <span className="font-medium">{t("createPost.step3.reviewTimeEnd")}: </span>
                    {new Date(post.event_time_end).toLocaleString()}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Report Button */}
        {isAuthenticated && (
          <div className="pt-4 border-t border-line flex justify-end">
            <button
              onClick={() => setIsReportModalOpen(true)}
              className="rounded-xl border border-red-200 text-red-600 bg-red-50/50 px-4 py-2 text-xs font-semibold hover:bg-red-50 transition"
            >
              {t("postDetail.reportButton")}
            </button>
          </div>
        )}

        {reportMessage && (
          <div className="rounded-2xl bg-emerald-50 border border-emerald-100 p-3 text-center text-xs text-emerald-700">
            {reportMessage}
          </div>
        )}
      </div>

      {/* Report Modal */}
      {isReportModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-xs">
          <div className="w-full max-w-sm rounded-3xl border border-line bg-panel p-5 space-y-4 shadow-xl animate-in fade-in zoom-in-95 duration-150">
            <h3 className="text-base font-bold text-ink">{t("postDetail.reportModalTitle")}</h3>

            <form onSubmit={handleReportSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-500 mb-1">
                  {t("postDetail.reportReasonLabel")}
                </label>
                <select
                  value={reportReason}
                  onChange={(e) => setReportReason(e.target.value)}
                  className="w-full rounded-2xl border border-line bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none"
                >
                  <option value="spam">{t("postDetail.reasons.spam")}</option>
                  <option value="abusive">{t("postDetail.reasons.abusive")}</option>
                  <option value="privacy">{t("postDetail.reasons.privacy")}</option>
                  <option value="duplicate">{t("postDetail.reasons.duplicate")}</option>
                  <option value="other">{t("postDetail.reasons.other")}</option>
                </select>
              </div>

              <div className="flex gap-2 justify-end">
                <button
                  type="button"
                  onClick={() => setIsReportModalOpen(false)}
                  className="rounded-xl border border-line bg-surface px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  {t("postDetail.cancel")}
                </button>
                <button
                  type="submit"
                  disabled={reportMutation.isPending}
                  className="rounded-xl bg-red-600 px-4 py-2 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-40"
                >
                  {t("postDetail.submitReport")}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}

function PostDetailImage({ imageId, alt }: { imageId: string; alt: string }) {
  const [isBroken, setIsBroken] = useState(false);

  if (isBroken) {
    return null;
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-surface">
      <img
        src={getImageUrl(imageId)}
        alt={alt}
        loading="lazy"
        onError={() => setIsBroken(true)}
        className="h-64 w-full object-cover"
      />
    </div>
  );
}
