import { useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "../features/auth/auth-context";
import {
  getConversations,
  getConversationDetail,
  sendMessage,
  getMessages,
} from "../features/posts/api/posts-api";

export function ChatPage() {
  const { t } = useTranslation();
  const { conversationId } = useParams<{ conversationId?: string }>();
  const { token, currentUser, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [messageBody, setMessageBody] = useState("");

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

  // Fetch conversations list
  const { data: conversations, isLoading: isListLoading } = useQuery({
    queryKey: ["conversations", token],
    queryFn: () => getConversations(token),
    enabled: Boolean(token),
  });

  // Fetch details if selected
  const { data: conversation, isLoading: isDetailLoading } = useQuery({
    queryKey: ["conversation-detail", conversationId, token],
    queryFn: () => getConversationDetail(conversationId!, token),
    enabled: Boolean(conversationId && token),
  });

  // Polling for messages
  const { data: polledMessages } = useQuery({
    queryKey: ["conversation-messages", conversationId, token],
    queryFn: () => getMessages(conversationId!, token),
    enabled: Boolean(conversationId && token),
    refetchInterval: 3000, // Poll every 3 seconds
  });

  // Send message mutation
  const sendMutation = useMutation({
    mutationFn: (body: string) => sendMessage(conversationId!, body, token),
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

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    if (!messageBody.trim()) return;
    sendMutation.mutate(messageBody);
  };

  const activeMessages = polledMessages || conversation?.messages || [];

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

        {/* Chat window */}
        <div className="flex flex-col rounded-3xl border border-line bg-panel overflow-hidden shadow-sm">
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
          <form onSubmit={handleSend} className="flex gap-2 border-t border-line bg-surface p-3">
            <input
              type="text"
              value={messageBody}
              onChange={(e) => setMessageBody(e.target.value)}
              placeholder={t("chat.placeholder")}
              className="flex-1 rounded-full border border-line bg-slate-50 px-4 py-2 text-xs focus:border-accent focus:bg-white focus:outline-none transition"
              disabled={sendMutation.isPending}
            />
            <button
              type="submit"
              disabled={sendMutation.isPending || !messageBody.trim()}
              className="rounded-full bg-accent px-4 py-2 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50 transition"
            >
              {t("chat.send")}
            </button>
          </form>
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
