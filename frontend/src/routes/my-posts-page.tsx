import { useState, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate } from "react-router-dom";

import { useAuth } from "../features/auth/auth-context";
import { fetchMyPosts, getImageUrl, resolvePost, fetchMatchCandidates, runMatchCandidates, startMatching, uploadPostImage } from "../features/posts/api/posts-api";

export function MyPostsPage() {
  const { t } = useTranslation();
  const { token, isAuthenticated, isLoading: isSessionLoading } = useAuth();
  const queryClient = useQueryClient();

  // Fetch my posts. All hooks must run unconditionally (Rules of Hooks), so
  // auth-gate via `enabled` rather than an early return before this point.
  const { data: posts, isLoading, isError } = useQuery({
    queryKey: ["my-posts", token],
    queryFn: () => fetchMyPosts(token!),
    enabled: Boolean(token) && isAuthenticated,
  });

  // Mutation for resolving a post
  const resolveMutation = useMutation({
    mutationFn: (postId: string) => resolvePost(postId, token!),
    onSuccess: () => {
      // Invalidate and refetch my-posts and public-posts
      queryClient.invalidateQueries({ queryKey: ["my-posts", token] });
      queryClient.invalidateQueries({ queryKey: ["public-posts"] });
      alert(t("myPosts.resolveSuccess"));
    },
    onError: () => {
      alert(t("myPosts.resolveError"));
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

  const handleResolve = (postId: string) => {
    if (window.confirm(t("myPosts.markResolved") + "?")) {
      resolveMutation.mutate(postId);
    }
  };

  return (
    <section className="ui-page">
      {/* Header block */}
      <div className="ui-card">
        <p className="ui-kicker">
          {t("common.cardLabel")}
        </p>
        <h2 className="ui-title mt-2">{t("myPosts.title")}</h2>
        <p className="ui-subtitle mt-2">{t("myPosts.description")}</p>
      </div>

      {/* Main list */}
      <div className="space-y-3">
        {isLoading && (
          <div className="ui-card-muted py-10">
            {t("health.loading")}
          </div>
        )}

        {isError && (
          <div className="rounded-3xl border border-rose-100 bg-rose-50 p-6 text-center text-sm text-rose-700">
            {t("auth.errors.request_failed")}
          </div>
        )}

        {!isLoading && !isError && (!posts || posts.length === 0) && (
          <div className="ui-card-muted">
            {t("myPosts.noPosts")}
          </div>
        )}

        {!isLoading &&
          !isError &&
          posts &&
          posts.map((post) => (
            <div key={post.id} className="ui-card space-y-3">
              <div className="flex items-start justify-between gap-2">
                <span
                  className={`inline-block rounded-full px-2 py-0.5 text-2xs font-semibold uppercase tracking-wider ${
                    post.post_type === "lost"
                      ? "border border-rose-100 bg-rose-50 text-rose-600"
                      : "border border-emerald-100 bg-emerald-50 text-emerald-600"
                  }`}
                >
                  {post.post_type === "lost" ? t("createPost.step1.lost") : t("createPost.step1.found")}
                </span>

                {/* Status Badge */}
                <span
                  className={`inline-block rounded-full border px-2 py-0.5 text-3xs font-semibold uppercase ${
                    post.status === "active"
                      ? "border-lavender/20 bg-lavenderSoft text-lavender"
                      : post.status === "draft"
                      ? "border-line bg-surface text-muted"
                      : post.status === "returned"
                      ? "border-emerald-100 bg-emerald-50 text-emerald-600"
                      : "border-rose-100 bg-rose-50 text-rose-700"
                  }`}
                >
                  {t(`myPosts.statuses.${post.status}`)}
                </span>
              </div>

              {post.public_image_ids.length > 0 && (
                <MyPostImage imageId={post.public_image_ids[0]} alt={post.title_public} />
              )}

              <div>
                <h3 className="text-base font-semibold text-ink">
                  {post.title_public || `[${t(`myPosts.statuses.draft`)}] ${t(`createPost.step1.categories.${post.category}`)}`}
                </h3>
                {post.description_public && (
                  <p className="mt-1 text-sm text-muted line-clamp-2">
                    {post.description_public}
                  </p>
                )}
                {/* For private view, we can also show location text if available */}
                {post.location_text && (
                  <div className="mt-2 text-xs text-muted">
                    <span className="font-semibold text-ink/70">{t("postDetail.location")}: </span>
                    <span>{post.location_text}</span>
                  </div>
                )}
                <div className="mt-1 text-xs text-muted/80">
                  {new Date(post.created_at).toLocaleString()}
                </div>
              </div>

              {/* Actions */}
              {post.status === "active" && (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
                  <PostImageUploadButton postId={post.id} token={token} />
                  <button
                    onClick={() => handleResolve(post.id)}
                    className="ui-btn-primary px-4 py-2 text-xs"
                  >
                    {t("myPosts.markResolved")}
                  </button>
                </div>
              )}

              {post.status === "draft" && (
                <div className="flex flex-wrap items-center justify-start border-t border-line pt-3">
                  <PostImageUploadButton postId={post.id} token={token} />
                </div>
              )}

              {post.status === "active" && (
                <MatchCandidatesSection postId={post.id} token={token} />
              )}
            </div>
          ))}
      </div>
    </section>
  );
}

function MyPostImage({ imageId, alt }: { imageId: string; alt: string }) {
  const [failed, setFailed] = useState(false);

  if (failed) return null;

  return (
    <img
      src={getImageUrl(imageId)}
      alt={alt}
      className="h-36 w-full rounded-xl border border-line object-cover"
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}

function MatchCandidatesSection({ postId, token }: { postId: string; token: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [isExpanded, setIsExpanded] = useState(false);

  const { data: candidates, isLoading } = useQuery({
    queryKey: ["match-candidates", postId],
    queryFn: () => fetchMatchCandidates(postId, token),
    enabled: isExpanded,
  });

  const runMutation = useMutation({
    mutationFn: () => runMatchCandidates(postId, token),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["match-candidates", postId] });
      alert(t("matching.running") + ` (${data.count} candidates)`);
    },
    onError: () => {
      alert(t("auth.errors.request_failed"));
    },
  });

  const startMutation = useMutation({
    mutationFn: (candidateId: string) => startMatching(candidateId, token),
    onSuccess: (data) => {
      alert(t("myPosts.resolveSuccess"));
      navigate(`/chat/${data.conversation_id}`);
    },
    onError: () => {
      alert(t("auth.errors.request_failed"));
    },
  });

  return (
    <div className="mt-3 pt-3 border-t border-line space-y-2">
      <div className="flex items-center justify-between">
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          className="text-xs font-semibold text-accent hover:underline flex items-center gap-1 focus:outline-none"
        >
          {isExpanded ? "▼" : "▶"} {t("matching.title")} {candidates ? `(${candidates.length})` : ""}
        </button>

        {isExpanded && (
          <button
            onClick={() => runMutation.mutate()}
            disabled={runMutation.isPending}
            className="rounded-lg bg-surface border border-line px-2 py-1 text-3xs font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50 transition"
          >
            {runMutation.isPending ? t("matching.running") : t("matching.runCheck")}
          </button>
        )}
      </div>

      {isExpanded && (
        <div className="space-y-2 pl-2">
          {isLoading && <div className="text-3xs text-slate-400 py-2">{t("health.loading")}</div>}

          {!isLoading && (!candidates || candidates.length === 0) && (
            <div className="text-3xs text-slate-400 py-2">{t("matching.noCandidates")}</div>
          )}

          {!isLoading &&
            candidates &&
            candidates.map((c) => (
              <div key={c.id} className="rounded-2xl border border-line bg-surface p-3 space-y-2 animate-in fade-in slide-in-from-top-1 duration-150">
                <div className="flex justify-between items-start gap-2">
                  <h4 className="text-xs font-bold text-ink leading-tight">
                    {c.candidate_post.title_public}
                  </h4>
                  <span
                    className={`inline-block rounded px-1.5 py-0.5 text-4xs font-bold uppercase tracking-wide border ${
                      c.score_level === "high"
                        ? "bg-emerald-50 text-emerald-600 border-emerald-100"
                        : c.score_level === "medium"
                        ? "bg-blue-50 text-blue-600 border-blue-100"
                        : "bg-slate-50 text-slate-600 border border-slate-100"
                    }`}
                  >
                    {t(`matching.levels.${c.score_level}`)} ({c.score}%)
                  </span>
                </div>

                {c.candidate_post.description_public && (
                  <p className="text-3xs text-slate-500 line-clamp-2">
                    {c.candidate_post.description_public}
                  </p>
                )}

                <div className={`grid gap-1 pt-1 text-4xs text-slate-400 font-semibold text-center uppercase tracking-wider bg-slate-50/50 p-1.5 rounded-lg border border-line ${
                  c.score_breakdown_json.semantic_score !== undefined && c.score_breakdown_json.semantic_score !== null
                    ? "grid-cols-6"
                    : "grid-cols-5"
                }`}>
                  <div>
                    <div className="text-slate-500">{t("matching.breakdown.category")}</div>
                    <div className="font-bold text-slate-700">{c.score_breakdown_json.category_score}%</div>
                  </div>
                  <div>
                    <div className="text-slate-500">{t("matching.breakdown.location")}</div>
                    <div className="font-bold text-slate-700">{c.score_breakdown_json.location_score}%</div>
                  </div>
                  <div>
                    <div className="text-slate-500">{t("matching.breakdown.time")}</div>
                    <div className="font-bold text-slate-700">{c.score_breakdown_json.time_score}%</div>
                  </div>
                  <div>
                    <div className="text-slate-500">{t("matching.breakdown.keyword")}</div>
                    <div className="font-bold text-slate-700">{c.score_breakdown_json.keyword_score}%</div>
                  </div>
                  {c.score_breakdown_json.semantic_score !== undefined && c.score_breakdown_json.semantic_score !== null && (
                    <div>
                      <div className="text-slate-500">{t("matching.breakdown.semantic")}</div>
                      <div className="font-bold text-slate-700">{c.score_breakdown_json.semantic_score}%</div>
                    </div>
                  )}
                  <div>
                    <div className="text-slate-500">{t("matching.breakdown.identity")}</div>
                    <div className="font-bold text-slate-700">
                      {c.score_breakdown_json.identity_score_if_available}%
                    </div>
                  </div>
                </div>

                <div className="flex justify-end pt-1">
                  {c.user_action === "started" ? (
                    <button
                      onClick={() => navigate("/chat")}
                      className="rounded bg-accent/10 border border-accent/20 px-2 py-1 text-4xs font-semibold text-accent hover:bg-accent/20 transition"
                    >
                      {t("nav.chat")}
                    </button>
                  ) : (
                    <button
                      onClick={() => startMutation.mutate(c.id)}
                      disabled={startMutation.isPending}
                      className="rounded bg-accent border border-accent px-2 py-1 text-4xs font-semibold text-white hover:bg-accent/90 disabled:opacity-50 transition"
                    >
                      {startMutation.isPending ? t("matching.running") : t("matching.startMatching")}
                    </button>
                  )}
                </div>
              </div>
            ))}
        </div>
      )}
    </div>
  );
}

/**
 * Minimal image upload button for post owner.
 * Attaches a public image to an active post so it can appear in Feed and My Posts.
 * Student-card uploads remain private unless they use the server-redacted path.
 */
function PostImageUploadButton({ postId, token }: { postId: string; token: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadPostImage(postId, file, "public", token),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-posts", token] });
      queryClient.invalidateQueries({ queryKey: ["public-posts"] });
      setError(null);
      setSuccess(true);
      setTimeout(() => setSuccess(false), 2000);
    },
    onError: (err: any) => {
      const code = err?.error_code;
      if (code === "unsupported_image_type") setError(t("images.invalidType"));
      else if (code === "image_too_large") setError(t("images.tooLarge"));
      else setError(t("images.uploadError"));
    },
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    uploadMutation.mutate(file);
    e.target.value = "";
  };

  return (
    <div className="flex items-center gap-2">
      <input
        ref={fileInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="hidden"
        onChange={handleFileChange}
      />
      <button
        type="button"
        onClick={() => fileInputRef.current?.click()}
        disabled={uploadMutation.isPending}
        title={t("images.uploadButton")}
        className="flex items-center gap-1.5 rounded-lg border border-line bg-slate-50 px-3 py-1.5 text-3xs font-semibold text-slate-600 hover:bg-slate-100 disabled:opacity-50 transition"
      >
        {uploadMutation.isPending ? "⏳" : "📎"}
        <span>{uploadMutation.isPending ? t("images.uploading") : t("images.uploadButton")}</span>
      </button>
      {success && <span className="text-3xs text-emerald-500">{t("images.uploadSuccess")}</span>}
      {error && <span className="text-3xs text-red-500">{error}</span>}
    </div>
  );
}
