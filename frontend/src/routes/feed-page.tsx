import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { fetchPublicPosts, getImageUrl, PostType, PostCategory } from "../features/posts/api/posts-api";

export function FeedPage() {
  const { t } = useTranslation();

  // Search & Filter state
  const [keyword, setKeyword] = useState("");
  const [postType, setPostType] = useState<PostType | "">("");
  const [category, setCategory] = useState<PostCategory | "">("");
  const [location, setLocation] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate] = useState(""); // Can be set via datepicker if needed
  const [localEndDate, setLocalEndDate] = useState(""); // Map to end_date

  const [page, setPage] = useState(1);
  const size = 5; // Fixed size per page for mobile view readability

  // Querying using react-query
  const { data, isLoading, isError } = useQuery({
    queryKey: ["public-posts", page, keyword, postType, category, location, startDate, localEndDate],
    queryFn: () =>
      fetchPublicPosts({
        page,
        size,
        keyword: keyword || undefined,
        post_type: postType ? (postType as PostType) : undefined,
        category: category ? (category as PostCategory) : undefined,
        location: location || undefined,
        start_date: startDate ? new Date(startDate).toISOString() : undefined,
        end_date: localEndDate ? new Date(localEndDate).toISOString() : undefined,
      }),
  });

  const handlePrevPage = () => {
    if (page > 1) setPage(page - 1);
  };

  const handleNextPage = () => {
    if (data && page < data.pages) setPage(page + 1);
  };

  return (
    <section className="space-y-4">
      {/* Title block */}
      <div className="rounded-3xl border border-line bg-panel p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
          {t("common.cardLabel")}
        </p>
        <h2 className="mt-2 text-lg font-semibold">{t("feed.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("feed.description")}</p>
      </div>

      {/* Filters block */}
      <div className="rounded-3xl border border-line bg-panel p-4 space-y-3">
        {/* Keyword Search */}
        <input
          type="text"
          placeholder={t("feed.searchPlaceholder")}
          value={keyword}
          onChange={(e) => {
            setKeyword(e.target.value);
            setPage(1);
          }}
          className="w-full rounded-2xl border border-line bg-surface px-4 py-3 text-sm focus:border-accent focus:outline-none"
        />

        <div className="grid grid-cols-2 gap-2">
          {/* Post Type filter */}
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">{t("feed.filterType")}</label>
            <select
              value={postType}
              onChange={(e) => {
                setPostType(e.target.value as PostType | "");
                setPage(1);
              }}
              className="w-full rounded-2xl border border-line bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none"
            >
              <option value="">{t("feed.all")}</option>
              <option value="lost">{t("createPost.step1.lost")}</option>
              <option value="found">{t("createPost.step1.found")}</option>
            </select>
          </div>

          {/* Category filter */}
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">{t("feed.filterCategory")}</label>
            <select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value as PostCategory | "");
                setPage(1);
              }}
              className="w-full rounded-2xl border border-line bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none"
            >
              <option value="">{t("feed.all")}</option>
              <option value="student_card">{t("createPost.step1.categories.student_card")}</option>
              <option value="wallet">{t("createPost.step1.categories.wallet")}</option>
              <option value="phone">{t("createPost.step1.categories.phone")}</option>
              <option value="key">{t("createPost.step1.categories.key")}</option>
              <option value="electronics">{t("createPost.step1.categories.electronics")}</option>
              <option value="vehicle_related">{t("createPost.step1.categories.vehicle_related")}</option>
              <option value="other">{t("createPost.step1.categories.other")}</option>
            </select>
          </div>
        </div>

        {/* Location Filter */}
        <div>
          <label className="block text-xs font-semibold text-slate-500 mb-1">{t("feed.filterLocation")}</label>
          <input
            type="text"
            placeholder={t("feed.locationPlaceholder")}
            value={location}
            onChange={(e) => {
              setLocation(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-2xl border border-line bg-surface px-4 py-2 text-sm focus:border-accent focus:outline-none"
          />
        </div>

        {/* Date Filter */}
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">{t("feed.filterStartDate")}</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => {
                setStartDate(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-2xl border border-line bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">{t("feed.filterEndDate")}</label>
            <input
              type="date"
              value={localEndDate}
              onChange={(e) => {
                setLocalEndDate(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-2xl border border-line bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Main feed list */}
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

        {!isLoading && !isError && (!data || data.items.length === 0) && (
          <div className="text-center py-8 text-sm text-slate-400">
            {t("feed.noPosts")}
          </div>
        )}

        {!isLoading &&
          !isError &&
          data &&
          data.items.map((post) => (
            <Link
              key={post.id}
              to={`/posts/${post.id}`}
              className="block rounded-3xl border border-line bg-panel p-4 hover:border-accent transition duration-150"
            >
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
                <span className="text-3xs text-slate-400">
                  {new Date(post.created_at).toLocaleDateString()}
                </span>
              </div>
              <h3 className="mt-2 text-base font-semibold text-ink leading-snug">
                {post.title_public}
              </h3>
              {post.public_image_ids.length > 0 && (
                <FeedPostImage imageId={post.public_image_ids[0]} alt={post.title_public} />
              )}
              {post.description_public && (
                <p className="mt-1 text-sm text-slate-500 line-clamp-2">
                  {post.description_public}
                </p>
              )}
              {post.location_public && (
                <div className="mt-3 flex items-center gap-1 text-2xs text-slate-400">
                  <span className="font-semibold">{t("postDetail.location")}:</span>
                  <span>{post.location_public}</span>
                </div>
              )}
            </Link>
          ))}
      </div>

      {/* Pagination Controls */}
      {!isLoading && !isError && data && data.pages > 1 && (
        <div className="flex items-center justify-between px-2 pt-2">
          <button
            onClick={handlePrevPage}
            disabled={page === 1}
            className="rounded-xl border border-line bg-panel px-4 py-2 text-sm font-semibold disabled:opacity-40"
          >
            {t("feed.prev")}
          </button>
          <span className="text-xs text-slate-500">
            {t("feed.pageInfo", { current: page, total: data.pages })}
          </span>
          <button
            onClick={handleNextPage}
            disabled={page === data.pages}
            className="rounded-xl border border-line bg-panel px-4 py-2 text-sm font-semibold disabled:opacity-40"
          >
            {t("feed.next")}
          </button>
        </div>
      )}
    </section>
  );
}

function FeedPostImage({ imageId, alt }: { imageId: string; alt: string }) {
  const [isBroken, setIsBroken] = useState(false);

  if (isBroken) {
    return null;
  }

  return (
    <div className="mt-3 overflow-hidden rounded-2xl border border-line bg-surface">
      <img
        src={getImageUrl(imageId)}
        alt={alt}
        loading="lazy"
        onError={() => setIsBroken(true)}
        className="h-48 w-full object-cover"
      />
    </div>
  );
}
