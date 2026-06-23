import { useTranslation } from "react-i18next";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Navigate } from "react-router-dom";

import { useAuth } from "../features/auth/auth-context";
import { fetchMyPosts, resolvePost } from "../features/posts/api/posts-api";

export function MyPostsPage() {
  const { t } = useTranslation();
  const { token, isAuthenticated } = useAuth();
  const queryClient = useQueryClient();

  // Route protection
  if (!isAuthenticated || !token) {
    return <Navigate to="/login" replace />;
  }

  // Fetch my posts
  const { data: posts, isLoading, isError } = useQuery({
    queryKey: ["my-posts", token],
    queryFn: () => fetchMyPosts(token),
    enabled: Boolean(token),
  });

  // Mutation for resolving a post
  const resolveMutation = useMutation({
    mutationFn: (postId: string) => resolvePost(postId, token),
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

  const handleResolve = (postId: string) => {
    if (window.confirm(t("myPosts.markResolved") + "?")) {
      resolveMutation.mutate(postId);
    }
  };

  return (
    <section className="space-y-4">
      {/* Header block */}
      <div className="rounded-3xl border border-line bg-panel p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
          {t("common.cardLabel")}
        </p>
        <h2 className="mt-2 text-lg font-semibold">{t("myPosts.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("myPosts.description")}</p>
      </div>

      {/* Main list */}
      <div className="space-y-3">
        {isLoading && (
          <div className="text-center py-8 text-sm text-slate-400">
            {t("health.loading")}
          </div>
        )}

        {isError && (
          <div className="text-center py-8 text-sm text-red-500">
            {t("auth.errors.request_failed")}
          </div>
        )}

        {!isLoading && !isError && (!posts || posts.length === 0) && (
          <div className="rounded-3xl border border-dashed border-line p-8 text-center text-sm text-slate-400">
            {t("myPosts.noPosts")}
          </div>
        )}

        {!isLoading &&
          !isError &&
          posts &&
          posts.map((post) => (
            <div key={post.id} className="rounded-3xl border border-line bg-panel p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <span
                  className={`inline-block rounded-full px-2 py-0.5 text-2xs font-semibold uppercase tracking-wider ${
                    post.post_type === "lost"
                      ? "bg-rose-50 text-rose-600"
                      : "bg-emerald-50 text-emerald-600"
                  }`}
                >
                  {post.post_type === "lost" ? t("createPost.step1.lost") : t("createPost.step1.found")}
                </span>

                {/* Status Badge */}
                <span
                  className={`inline-block rounded px-2 py-0.5 text-3xs font-semibold uppercase ${
                    post.status === "active"
                      ? "bg-blue-50 text-blue-600"
                      : post.status === "draft"
                      ? "bg-slate-100 text-slate-600"
                      : post.status === "returned"
                      ? "bg-emerald-100 text-emerald-600"
                      : "bg-red-50 text-red-600"
                  }`}
                >
                  {t(`myPosts.statuses.${post.status}`)}
                </span>
              </div>

              <div>
                <h3 className="text-base font-semibold text-ink">
                  {post.title_public || `[${t(`myPosts.statuses.draft`)}] ${t(`createPost.step1.categories.${post.category}`)}`}
                </h3>
                {post.description_public && (
                  <p className="mt-1 text-sm text-slate-500 line-clamp-2">
                    {post.description_public}
                  </p>
                )}
                {/* For private view, we can also show location text if available */}
                {post.location_text && (
                  <div className="mt-2 text-2xs text-slate-400">
                    <span className="font-semibold">{t("postDetail.location")}: </span>
                    <span>{post.location_text}</span>
                  </div>
                )}
                <div className="mt-1 text-3xs text-slate-400">
                  {new Date(post.created_at).toLocaleString()}
                </div>
              </div>

              {/* Actions */}
              {post.status === "active" && (
                <div className="pt-2 border-t border-line flex justify-end">
                  <button
                    onClick={() => handleResolve(post.id)}
                    className="rounded-xl bg-accent px-4 py-2 text-xs font-semibold text-white hover:opacity-90 transition"
                  >
                    {t("myPosts.markResolved")}
                  </button>
                </div>
              )}
            </div>
          ))}
      </div>
    </section>
  );
}
