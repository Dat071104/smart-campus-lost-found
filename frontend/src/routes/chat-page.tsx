import { useState, useRef, useEffect } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "../features/auth/auth-context";
import {
  getConversations,
  getConversationDetail,
  sendMessage,
  getMessages,
  getMatchConfirmations,
  submitMatchConfirmation,
  uploadConversationImage,
  getImageUrl,
} from "../features/posts/api/posts-api";


const POLL_INTERVAL_MS = 3000;

/** Tracks document visibility so polling can pause on a backgrounded tab. */
function useIsDocumentVisible(): boolean {
  const [isVisible, setIsVisible] = useState(
    typeof document === "undefined" ? true : document.visibilityState === "visible"
  );

  useEffect(() => {
    const handleVisibilityChange = () => setIsVisible(document.visibilityState === "visible");
    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => document.removeEventListener("visibilitychange", handleVisibilityChange);
  }, []);

  return isVisible;
}

export function ChatPage() {
  const { t } = useTranslation();
  const { conversationId } = useParams<{ conversationId?: string }>();
  const { token, currentUser, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [messageBody, setMessageBody] = useState("");
  const [imageUploadError, setImageUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const isDocumentVisible = useIsDocumentVisible();
  const [now, setNow] = useState(() => Date.now());
  const isPollingActive = Boolean(conversationId && token) && isDocumentVisible;

  // Ticks the "last updated Xs ago" label; only runs while the thread is open and visible.
  // Declared before the early auth-guard return below to keep hook order stable.
  useEffect(() => {
    if (!isPollingActive) return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [isPollingActive]);

  // Fetch conversations list
  const { data: conversations, isLoading: isListLoading } = useQuery({
    queryKey: ["conversations", token],
    queryFn: () => getConversations(token!),
    enabled: Boolean(token),
  });

  // Fetch details if selected
  const { data: conversation, isLoading: isDetailLoading } = useQuery({
    queryKey: ["conversation-detail", conversationId, token],
    queryFn: () => getConversationDetail(conversationId!, token!),
    enabled: Boolean(conversationId && token),
  });

  // Polling for messages — paused when the tab is hidden or no conversation is open
  const {
    data: polledMessages,
    dataUpdatedAt: messagesUpdatedAt,
    isFetching: isMessagesFetching,
  } = useQuery({
    queryKey: ["conversation-messages", conversationId, token],
    queryFn: () => getMessages(conversationId!, token!),
    enabled: Boolean(conversationId && token),
    refetchInterval: isPollingActive ? POLL_INTERVAL_MS : false,
    refetchIntervalInBackground: false,
  });

  // Send message mutation
  const sendMutation = useMutation({
    mutationFn: (body: string) => sendMessage(conversationId!, body, token!),
    onSuccess: () => {
      setMessageBody("");
      queryClient.invalidateQueries({
        queryKey: ["conversation-messages", conversationId, token],
      });
      queryClient.invalidateQueries({
        queryKey: ["conversations", token],
      });
    },
    onError: (err: any) => {
      alert(t("auth.errors.request_failed"));
    },
  });

  // Image upload mutation
  const imageMutation = useMutation({
    mutationFn: (file: File) => uploadConversationImage(conversationId!, file, token!),
    onSuccess: () => {
      setImageUploadError(null);
      queryClient.invalidateQueries({
        queryKey: ["conversation-messages", conversationId, token],
      });
    },
    onError: (err: any) => {
      const code = err?.error_code;
      if (code === "unsupported_image_type") {
        setImageUploadError(t("images.invalidType"));
      } else if (code === "image_too_large") {
        setImageUploadError(t("images.tooLarge"));
      } else {
        setImageUploadError(t("images.uploadError"));
      }
    },
  });

  const handleImageSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setImageUploadError(null);
    imageMutation.mutate(file);
    // Reset input so same file can be re-selected
    e.target.value = "";
  };

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    if (!messageBody.trim()) return;
    sendMutation.mutate(messageBody);
  };

  const activeMessages = polledMessages || conversation?.messages || [];


  // Fetch confirmations
  const { data: confirmationsStatus } = useQuery({
    queryKey: ["match-confirmations", conversation?.match_id, token],
    queryFn: () => getMatchConfirmations(conversation!.match_id, token!),
    enabled: Boolean(conversation?.match_id && token),
    refetchInterval: isPollingActive ? POLL_INTERVAL_MS : false,
    refetchIntervalInBackground: false,
  });

  // Mutation to submit confirmation
  const confirmationMutation = useMutation({
    mutationFn: (confirmationType: string) =>
      submitMatchConfirmation(conversation!.match_id, confirmationType, token!),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["match-confirmations", conversation?.match_id, token],
      });
      queryClient.invalidateQueries({
        queryKey: ["conversation-detail", conversationId, token],
      });
      queryClient.invalidateQueries({
        queryKey: ["conversation-messages", conversationId, token],
      });
    },
    onError: () => {
      alert(t("auth.errors.request_failed"));
    },
  });

  if (!isAuthenticated || !token || !currentUser) {
    return (
      <div className="rounded-3xl border border-line bg-panel p-4 text-center">
        <h2 className="text-lg font-semibold">{t("createPost.authRequired.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("createPost.authRequired.message")}</p>
        <Link
          to="/login"
          className="mt-4 inline-block rounded-xl bg-accent px-4 py-2 text-xs font-semibold text-white hover:opacity-90 transition"
        >
          {t("createPost.authRequired.login")}
        </Link>
      </div>
    );
  }

  // Rendering Detail Thread
  if (conversationId) {
    if (isDetailLoading) {
      return (
        <div className="text-center py-8 text-sm text-slate-400">
          {t("health.loading")}
        </div>
      );
    }

    if (!conversation) {
      return (
        <div className="rounded-3xl border border-line bg-panel p-4 text-center">
          <h2 className="text-base font-semibold text-red-500">
            {t("chat.errors.conversation_not_found")}
          </h2>
          <button
            onClick={() => navigate("/chat")}
            className="mt-4 rounded-xl bg-slate-100 border border-line px-4 py-2 text-xs font-semibold hover:bg-slate-50 transition"
          >
            ← {t("createPost.back")}
          </button>
        </div>
      );
    }

    const partnerPost =
      currentUser.id === conversation.lost_post.owner_user_id
        ? conversation.found_post
        : conversation.lost_post;

    const isLostOwner = currentUser.id === conversation.lost_post.owner_user_id;
    const isFoundOwner = currentUser.id === conversation.found_post.owner_user_id;

    const lostIdentityConfirmed = confirmationsStatus?.confirmations.some(
      (c) =>
        c.user_id === conversation.lost_post.owner_user_id &&
        c.confirmation_type === "item_identity_confirmed"
    ) || false;
    const lostHandoverConfirmed = confirmationsStatus?.confirmations.some(
      (c) =>
        c.user_id === conversation.lost_post.owner_user_id &&
        c.confirmation_type === "handover_completed"
    ) || false;

    const foundIdentityConfirmed = confirmationsStatus?.confirmations.some(
      (c) =>
        c.user_id === conversation.found_post.owner_user_id &&
        c.confirmation_type === "item_identity_confirmed"
    ) || false;
    const foundHandoverConfirmed = confirmationsStatus?.confirmations.some(
      (c) =>
        c.user_id === conversation.found_post.owner_user_id &&
        c.confirmation_type === "handover_completed"
    ) || false;

    const myIdentityConfirmed = isLostOwner ? lostIdentityConfirmed : foundIdentityConfirmed;
    const myHandoverConfirmed = isLostOwner ? lostHandoverConfirmed : foundHandoverConfirmed;

    const isResolved =
      conversation.status === "resolved" ||
      confirmationsStatus?.match_status === "resolved";

    const secondsSinceUpdate =
      messagesUpdatedAt > 0 ? Math.max(0, Math.floor((now - messagesUpdatedAt) / 1000)) : null;

    return (
      <section className="space-y-4">
        {/* Detail Header */}
        <div className="flex items-center gap-3 rounded-3xl border border-line bg-panel p-4 shadow-sm">
          <button
            onClick={() => navigate("/chat")}
            className="flex h-8 w-8 items-center justify-center rounded-full border border-line bg-surface text-sm text-slate-600 hover:bg-slate-50 transition focus:outline-none"
            aria-label={t("createPost.back")}
          >
            ←
          </button>
          <div className="flex-1">
            <h3 className="text-sm font-semibold text-ink leading-tight">
              {partnerPost.title_public}
            </h3>
            <p className="text-3xs text-slate-500 mt-0.5">
              📍 {partnerPost.location_public}
            </p>
          </div>
          <span
            className={`rounded-full px-2 py-0.5 text-4xs font-bold uppercase tracking-wider ${
              partnerPost.post_type === "lost"
                ? "bg-rose-50 text-rose-600 border border-rose-100"
                : "bg-emerald-50 text-emerald-600 border border-emerald-100"
            }`}
          >
            {partnerPost.post_type === "lost"
              ? t("createPost.step1.lost")
              : t("createPost.step1.found")}
          </span>
        </div>

        {/* Realtime polling indicator */}
        <div
          data-testid="realtime-indicator"
          className="flex items-center gap-1.5 px-1 text-4xs text-slate-400"
        >
          <span
            className={`inline-block h-1.5 w-1.5 rounded-full ${
              isPollingActive
                ? isMessagesFetching
                  ? "bg-accent animate-pulse"
                  : "bg-emerald-400"
                : "bg-slate-300"
            }`}
            aria-hidden="true"
          />
          <span>
            {isPollingActive
              ? t("chat.realtime.live")
              : t("chat.realtime.paused")}
            {secondsSinceUpdate !== null && (
              <>
                {" · "}
                {secondsSinceUpdate <= 1
                  ? t("chat.realtime.updatedJustNow")
                  : t("chat.realtime.updatedSecondsAgo", { seconds: secondsSinceUpdate })}
              </>
            )}
          </span>
        </div>

        {/* Chat window */}
        <div className="flex flex-col rounded-3xl border border-line bg-panel overflow-hidden shadow-sm">
          {/* Confirmation Progress Section */}
          <div className="border-b border-line bg-slate-50 p-4">
            <div className="flex flex-col gap-3">
              <div className="flex justify-between items-center">
                <span className="text-xs font-bold text-slate-700">{t("chat.confirmations.title")}</span>
                {isResolved && (
                  <span className="rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200 px-2.5 py-0.5 text-4xs font-bold uppercase tracking-wider">
                    {t("myPosts.statuses.returned")}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-2 gap-4 text-3xs">
                {/* Lost owner progress */}
                <div className="space-y-1.5 bg-white border border-line rounded-2xl p-3">
                  <p className="font-semibold text-slate-600">
                    👤 {isLostOwner ? t("chat.confirmations.yourStatus") : t("chat.confirmations.partnerStatus")} ({t("createPost.step1.lost")})
                  </p>
                  <div className="flex items-center gap-1.5">
                    <span className={lostIdentityConfirmed ? "text-emerald-500" : "text-slate-400"}>
                      {lostIdentityConfirmed ? "●" : "○"}
                    </span>
                    <span>{t("chat.confirmations.identity")}: {lostIdentityConfirmed ? t("chat.confirmations.confirmed") : t("chat.confirmations.pending")}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className={lostHandoverConfirmed ? "text-emerald-500" : "text-slate-400"}>
                      {lostHandoverConfirmed ? "●" : "○"}
                    </span>
                    <span>{t("chat.confirmations.handover")}: {lostHandoverConfirmed ? t("chat.confirmations.confirmed") : t("chat.confirmations.pending")}</span>
                  </div>
                </div>

                {/* Found owner progress */}
                <div className="space-y-1.5 bg-white border border-line rounded-2xl p-3">
                  <p className="font-semibold text-slate-600">
                    👤 {isFoundOwner ? t("chat.confirmations.yourStatus") : t("chat.confirmations.partnerStatus")} ({t("createPost.step1.found")})
                  </p>
                  <div className="flex items-center gap-1.5">
                    <span className={foundIdentityConfirmed ? "text-emerald-500" : "text-slate-400"}>
                      {foundIdentityConfirmed ? "●" : "○"}
                    </span>
                    <span>{t("chat.confirmations.identity")}: {foundIdentityConfirmed ? t("chat.confirmations.confirmed") : t("chat.confirmations.pending")}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className={foundHandoverConfirmed ? "text-emerald-500" : "text-slate-400"}>
                      {foundHandoverConfirmed ? "●" : "○"}
                    </span>
                    <span>{t("chat.confirmations.handover")}: {foundHandoverConfirmed ? t("chat.confirmations.confirmed") : t("chat.confirmations.pending")}</span>
                  </div>
                </div>
              </div>

              {!isResolved && (
                <div className="flex gap-2 mt-1">
                  <button
                    onClick={() => confirmationMutation.mutate("item_identity_confirmed")}
                    disabled={myIdentityConfirmed || confirmationMutation.isPending}
                    className="flex-1 rounded-xl bg-surface border border-line text-ink hover:bg-slate-100 disabled:bg-slate-100 disabled:opacity-50 px-3 py-2 text-3xs font-semibold transition"
                  >
                    {myIdentityConfirmed ? `✓ ${t("chat.confirmations.identity")}` : t("chat.confirmations.btnConfirmIdentity")}
                  </button>
                  <button
                    onClick={() => confirmationMutation.mutate("handover_completed")}
                    disabled={myHandoverConfirmed || confirmationMutation.isPending}
                    className="flex-1 rounded-xl bg-surface border border-line text-ink hover:bg-slate-100 disabled:bg-slate-100 disabled:opacity-50 px-3 py-2 text-3xs font-semibold transition"
                  >
                    {myHandoverConfirmed ? `✓ ${t("chat.confirmations.handover")}` : t("chat.confirmations.btnConfirmHandover")}
                  </button>
                </div>
              )}

              {isResolved && (
                <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-3xs font-semibold rounded-xl p-2.5 text-center mt-1">
                  🎉 {t("chat.confirmations.resolvedBanner")}
                </div>
              )}
            </div>
          </div>

          {/* Thread messages */}
          <div className="flex flex-col gap-2 p-4 min-h-[300px] max-h-[450px] overflow-y-auto">
            {activeMessages.map((msg) => {
              if (msg.message_type === "system") {
                return (
                  <div
                    key={msg.id}
                    className="self-center my-2 text-center text-3xs italic text-slate-500 bg-slate-50 border border-line rounded-xl px-4 py-2 max-w-[90%]"
                  >
                    {msg.body}
                  </div>
                );
              }

              if (msg.message_type === "image") {
                const isMe = msg.sender_user_id === currentUser.id;
                return (
                  <div
                    key={msg.id}
                    className={`max-w-[80%] rounded-2xl overflow-hidden ${
                      isMe ? "self-end" : "self-start"
                    }`}
                  >
                    <img
                      src={getImageUrl(msg.body)}
                      alt=""
                      className="max-w-full max-h-60 object-contain rounded-2xl border border-line"
                      loading="lazy"
                    />
                    <span
                      className={`block text-4xs mt-1 text-right ${
                        isMe ? "text-slate-400" : "text-slate-400"
                      }`}
                    >
                      {new Date(msg.created_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>
                );
              }

              const isMe = msg.sender_user_id === currentUser.id;
              return (
                <div
                  key={msg.id}
                  className={`max-w-[80%] rounded-2xl px-3 py-2 text-xs leading-relaxed ${
                    isMe
                      ? "self-end bg-accent text-white rounded-br-sm"
                      : "self-start bg-surface border border-line text-ink rounded-bl-sm"
                  }`}
                >
                  <p>{msg.body}</p>
                  <span
                    className={`block text-4xs mt-1 text-right ${
                      isMe ? "text-blue-200" : "text-slate-400"
                    }`}
                  >
                    {new Date(msg.created_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </div>
              );
            })}
          </div>

          {/* Chat input */}
          <div className="border-t border-line bg-surface">
            {imageUploadError && (
              <p className="px-4 pt-2 text-3xs text-red-500">{imageUploadError}</p>
            )}
            <form onSubmit={handleSend} className="flex gap-2 p-3">
              {/* Hidden file input */}
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={handleImageSelect}
                disabled={imageMutation.isPending || isResolved}
              />
              {/* Image attach button */}
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={imageMutation.isPending || isResolved}
                title={t("images.uploadButton")}
                className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full border border-line bg-slate-100 text-slate-600 hover:bg-slate-200 disabled:opacity-40 transition"
                aria-label={t("images.uploadButton")}
              >
                {imageMutation.isPending ? "⏳" : "📎"}
              </button>
              <input
                type="text"
                value={messageBody}
                onChange={(e) => setMessageBody(e.target.value)}
                placeholder={isResolved ? t("chat.confirmations.resolvedBanner") : t("chat.placeholder")}
                className="flex-1 rounded-full border border-line bg-slate-50 px-4 py-2 text-xs focus:border-accent focus:bg-white focus:outline-none transition"
                disabled={sendMutation.isPending || isResolved}
              />
              <button
                type="submit"
                disabled={sendMutation.isPending || isResolved || !messageBody.trim()}
                className="rounded-full bg-accent px-4 py-2 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50 transition"
              >
                {t("chat.send")}
              </button>
            </form>
          </div>
        </div>
      </section>
    );
  }

  // Rendering Conversations List
  return (
    <section className="space-y-4">
      {/* Header block */}
      <div className="rounded-3xl border border-line bg-panel p-4">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
          {t("common.cardLabel")}
        </p>
        <h2 className="mt-2 text-lg font-semibold">{t("chat.title")}</h2>
        <p className="mt-2 text-sm text-slate-600">{t("chat.subtitle")}</p>
      </div>

      {/* Conversations grid */}
      <div className="space-y-3">
        {isListLoading && (
          <div className="text-center py-8 text-sm text-slate-400">
            {t("health.loading")}
          </div>
        )}

        {!isListLoading && (!conversations || conversations.length === 0) && (
          <div className="rounded-3xl border border-dashed border-line p-8 text-center text-sm text-slate-400">
            {t("chat.empty")}
          </div>
        )}

        {!isListLoading &&
          conversations &&
          conversations.map((conv) => {
            const partnerPost =
              currentUser.id === conv.lost_post.owner_user_id
                ? conv.found_post
                : conv.lost_post;

            return (
              <div
                key={conv.id}
                onClick={() => navigate(`/chat/${conv.id}`)}
                className="rounded-3xl border border-line bg-panel p-4 hover:border-accent cursor-pointer transition shadow-sm space-y-2"
              >
                <div className="flex justify-between items-start gap-2">
                  <h3 className="text-xs font-bold text-ink leading-tight">
                    {partnerPost.title_public}
                  </h3>
                  <span
                    className={`inline-block rounded px-1.5 py-0.5 text-4xs font-bold uppercase tracking-wide border ${
                      partnerPost.post_type === "lost"
                        ? "bg-rose-50 text-rose-600 border-rose-100"
                        : "bg-emerald-50 text-emerald-600 border-emerald-100"
                    }`}
                  >
                    {partnerPost.post_type === "lost"
                      ? t("createPost.step1.lost")
                      : t("createPost.step1.found")}
                  </span>
                </div>

                {conv.last_message ? (
                  <p className="text-3xs text-slate-500 line-clamp-1">
                    {conv.last_message.message_type === "system"
                      ? `[System] ${conv.last_message.body}`
                      : conv.last_message.body}
                  </p>
                ) : (
                  <p className="text-3xs text-slate-400 italic">{t("chat.noMessages")}</p>
                )}

                <div className="text-4xs text-slate-400 text-right mt-1">
                  {new Date(conv.updated_at).toLocaleString()}
                </div>
              </div>
            );
          })}
      </div>
    </section>
  );
}
