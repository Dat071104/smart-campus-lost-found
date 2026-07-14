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
    <section className="ui-page">
      {/* Title block */}
      <div className="ui-card">
        <p className="ui-kicker">
          {t("common.cardLabel")}
        </p>
        <h2 className="ui-title mt-2">{t("feed.title")}</h2>
        <p className="ui-subtitle mt-2">{t("feed.description")}</p>
      </div>

      {/* Filters block */}
      <div className="ui-card space-y-3">
        {/* Keyword Search */}
        <input
          type="text"
          placeholder={t("feed.searchPlaceholder")}
          value={keyword}
          onChange={(e) => {
            setKeyword(e.target.value);
            setPage(1);
          }}
          className="ui-input"
        />

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {/* Post Type filter */}
          <div>
            <label className="ui-label">{t("feed.filterType")}</label>
            <select
              value={postType}
              onChange={(e) => {
                setPostType(e.target.value as PostType | "");
                setPage(1);
              }}
              className="ui-select"
            >
              <option value="">{t("feed.all")}</option>
              <option value="lost">{t("createPost.step1.lost")}</option>
              <option value="found">{t("createPost.step1.found")}</option>
            </select>
          </div>

          {/* Category filter */}
          <div>
            <label className="ui-label">{t("feed.filterCategory")}</label>
            <select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value as PostCategory | "");
                setPage(1);
              }}
              className="ui-select"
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
          <label className="ui-label">{t("feed.filterLocation")}</label>
          <input
            type="text"
            placeholder={t("feed.locationPlaceholder")}
            value={location}
            onChange={(e) => {
              setLocation(e.target.value);
              setPage(1);
            }}
            className="ui-input py-2.5"
          />
        </div>

        {/* Date Filter */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="ui-label">{t("feed.filterStartDate")}</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => {
                setStartDate(e.target.value);
                setPage(1);
              }}
              className="ui-select"
            />
          </div>
          <div>
            <label className="ui-label">{t("feed.filterEndDate")}</label>
            <input
              type="date"
              value={localEndDate}
              onChange={(e) => {
                setLocalEndDate(e.target.value);
                setPage(1);
              }}
              className="ui-select"
            />
          </div>
        </div>
      </div>

      {/* Main feed list */}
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

        {!isLoading && !isError && (!data || data.items.length === 0) && (
          <div className="ui-card-muted">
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
              className="block rounded-3xl border border-line bg-panel p-4 shadow-card transition duration-150 hover:border-navy/30 hover:shadow-md"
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
                <span className="text-xs text-muted">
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
                <p className="mt-2 text-sm leading-relaxed text-muted line-clamp-2">
                  {post.description_public}
                </p>
              )}
              {post.location_public && (
                <div className="mt-3 flex items-center gap-1.5 text-xs text-muted">
                  <span className="font-semibold text-ink/70">{t("postDetail.location")}:</span>
                  <span>{post.location_public}</span>
                </div>
              )}
            </Link>
          ))}
      </div>

      {/* Pagination Controls */}
      {!isLoading && !isError && data && data.pages > 1 && (
        <div className="flex items-center justify-between gap-3 pt-1">
          <button
            onClick={handlePrevPage}
            disabled={page === 1}
            className="ui-btn-secondary px-4 py-2 text-sm"
          >
            {t("feed.prev")}
          </button>
          <span className="text-xs font-medium text-muted">
            {t("feed.pageInfo", { current: page, total: data.pages })}
          </span>
          <button
            onClick={handleNextPage}
            disabled={page === data.pages}
            className="ui-btn-secondary px-4 py-2 text-sm"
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
    <div className="mt-3 flex justify-center overflow-hidden rounded-2xl border border-line bg-surface">
      <img
        src={getImageUrl(imageId)}
        alt={alt}
        loading="lazy"
        onError={() => setIsBroken(true)}
        className="block h-auto max-h-[28rem] w-full object-contain"
      />
    </div>
  );
}
