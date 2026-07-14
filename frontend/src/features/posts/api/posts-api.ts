import { apiRequest, apiUpload } from "../../../lib/api-client";

export type PostType = "lost" | "found";

export type PostCategory =
  | "student_card"
  | "wallet"
  | "phone"
  | "key"
  | "electronics"
  | "vehicle_related"
  | "other";

export interface DraftCreateRequest {
  post_type: PostType;
  category: PostCategory;
  description?: string | null;
  location_text?: string | null;
  event_time_start?: string | null;
  event_time_end?: string | null;
  private_identifying_info?: string | null;
  raw_form_json_private?: Record<string, unknown> | null;
}

export interface DraftDetailResponse {
  id: string;
  owner_user_id: string;
  post_type: PostType;
  category: PostCategory;
  title_public: string;
  description_public: string | null;
  description_private: string | null;
  raw_form_json_private: Record<string, unknown> | null;
  location_text: string | null;
  location_normalized: string | null;
  event_time_start: string | null;
  event_time_end: string | null;
  status: string;
  public_image_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface DraftPreviewResponse {
  id: string;
  post_type: PostType;
  category: PostCategory;
  title_public: string;
  description_public: string | null;
  location_public: string | null;
  preview_token: string;
  event_time_start: string | null;
  event_time_end: string | null;
  status: string;
}

export interface PublishResponse {
  id: string;
  owner_user_id: string;
  post_type: PostType;
  category: PostCategory;
  title_public: string;
  description_public: string | null;
  location_public: string | null;
  event_time_start: string | null;
  event_time_end: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export function createDraft(payload: DraftCreateRequest, authToken: string) {
  return apiRequest<DraftDetailResponse>("/api/v1/posts/drafts", {
    method: "POST",
    authToken,
    body: JSON.stringify(payload),
  });
}

export function generatePreview(postId: string, authToken: string) {
  return apiRequest<DraftPreviewResponse>(`/api/v1/posts/drafts/${postId}/preview`, {
    method: "POST",
    authToken,
  });
}

export function confirmPublish(postId: string, previewToken: string, authToken: string) {
  return apiRequest<PublishResponse>(`/api/v1/posts/drafts/${postId}/publish`, {
    method: "POST",
    authToken,
    body: JSON.stringify({ confirm: true, preview_token: previewToken }),
  });
}

export interface PublicPostsParams {
  page?: number;
  size?: number;
  keyword?: string;
  post_type?: PostType;
  category?: PostCategory;
  location?: string;
  start_date?: string;
  end_date?: string;
}

export interface PublicPostItem {
  id: string;
  owner_user_id: string;
  post_type: PostType;
  category: PostCategory;
  title_public: string;
  description_public: string | null;
  location_public: string | null;
  event_time_start: string | null;
  event_time_end: string | null;
  status: string;
  public_image_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface PublicPostsResponse {
  items: PublicPostItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface ReportResponse {
  id: string;
  reporter_user_id: string;
  post_id: string;
  reason_key: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export function fetchPublicPosts(params?: PublicPostsParams) {
  const searchParams = new URLSearchParams();
  if (params) {
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== "") {
        searchParams.append(key, String(val));
      }
    });
  }
  const queryStr = searchParams.toString();
  const url = queryStr ? `/api/v1/posts?${queryStr}` : "/api/v1/posts";
  return apiRequest<PublicPostsResponse>(url, {
    method: "GET",
  });
}

export function fetchPublicPostDetail(postId: string) {
  return apiRequest<PublicPostItem>(`/api/v1/posts/${postId}`, {
    method: "GET",
  });
}

export function fetchMyPosts(authToken: string) {
  return apiRequest<DraftDetailResponse[]>("/api/v1/posts/my", {
    method: "GET",
    authToken,
  });
}

export function resolvePost(postId: string, authToken: string) {
  return apiRequest<PublishResponse>(`/api/v1/posts/${postId}/resolve`, {
    method: "POST",
    authToken,
  });
}

export function reportPost(postId: string, reasonKey: string, authToken: string) {
  return apiRequest<ReportResponse>(`/api/v1/posts/${postId}/reports`, {
    method: "POST",
    authToken,
    body: JSON.stringify({ reason_key: reasonKey }),
  });
}

export interface MatchCandidateResponse {
  id: string;
  source_post_id: string;
  candidate_post_id: string;
  score: number;
  score_level: string;
  score_breakdown_json: {
    category_score: number;
    location_score: number;
    time_score: number;
    keyword_score: number;
    identity_score_if_available: number;
    semantic_score?: number | null;
  };
  system_status: string;
  user_action: string | null;
  candidate_post: PublicPostItem;
  created_at: string;
  updated_at: string;
}

export interface MatchCandidateRunResponse {
  count: number;
  message: string | null;
}

/** Stage D: deterministic match preview before draft creation (no persisted candidates). */
export interface MatchPreviewRequest {
  post_type: PostType;
  category: PostCategory;
  description?: string | null;
  location_text?: string | null;
  event_time_start?: string | null;
  event_time_end?: string | null;
}

export interface MatchPreviewItem {
  candidate_post_id: string;
  score: number;
  score_level: string;
  score_breakdown_json: {
    category_score: number;
    location_score: number;
    time_score: number;
    keyword_score: number;
    identity_score_if_available: number;
    semantic_score?: number | null;
  };
  candidate_post: PublicPostItem;
}

export interface MatchPreviewResponse {
  count: number;
  items: MatchPreviewItem[];
  message: string | null;
}

export function previewMatchCandidates(payload: MatchPreviewRequest, authToken: string) {
  return apiRequest<MatchPreviewResponse>("/api/v1/match-candidates/preview", {
    method: "POST",
    authToken,
    body: JSON.stringify(payload),
  });
}

export function runMatchCandidates(postId: string, authToken: string) {
  return apiRequest<MatchCandidateRunResponse>(`/api/v1/posts/${postId}/match-candidates/run`, {
    method: "POST",
    authToken,
  });
}

export function fetchMatchCandidates(postId: string, authToken: string) {
  return apiRequest<MatchCandidateResponse[]>(`/api/v1/posts/${postId}/match-candidates`, {
    method: "GET",
    authToken,
  });
}

export interface MatchStartResponse {
  match_id: string;
  conversation_id: string;
  status: string;
}

export interface MessageResponse {
  id: string;
  conversation_id: string;
  sender_user_id: string | null;
  message_type: string;
  body: string;
  created_at: string;
}

export interface ConversationShortResponse {
  id: string;
  match_id: string;
  status: string;
  created_at: string;
  updated_at: string;
  lost_post: PublicPostItem;
  found_post: PublicPostItem;
  last_message: MessageResponse | null;
}

export interface ConversationDetailResponse {
  id: string;
  match_id: string;
  status: string;
  created_at: string;
  updated_at: string;
  lost_post: PublicPostItem;
  found_post: PublicPostItem;
  messages: MessageResponse[];
}

export interface NotificationResponse {
  id: string;
  recipient_user_id: string;
  actor_user_id: string | null;
  notification_type: string;
  entity_type: string;
  entity_id: string;
  title_key: string;
  message_key: string;
  metadata_json: Record<string, unknown> | null;
  read_at: string | null;
  created_at: string;
}

export interface NotificationUnreadCountResponse {
  unread_count: number;
}

export function startMatching(candidateId: string, authToken: string) {
  return apiRequest<MatchStartResponse>(`/api/v1/match-candidates/${candidateId}/start`, {
    method: "POST",
    authToken,
  });
}

export function getConversations(authToken: string) {
  return apiRequest<ConversationShortResponse[]>("/api/v1/conversations", {
    method: "GET",
    authToken,
  });
}

export function getConversationDetail(conversationId: string, authToken: string) {
  return apiRequest<ConversationDetailResponse>(`/api/v1/conversations/${conversationId}`, {
    method: "GET",
    authToken,
  });
}

export function getMessages(conversationId: string, authToken: string, after?: string) {
  const url = after
    ? `/api/v1/conversations/${conversationId}/messages?after=${encodeURIComponent(after)}`
    : `/api/v1/conversations/${conversationId}/messages`;
  return apiRequest<MessageResponse[]>(url, {
    method: "GET",
    authToken,
  });
}

export function sendMessage(conversationId: string, body: string, authToken: string) {
  return apiRequest<MessageResponse>(`/api/v1/conversations/${conversationId}/messages`, {
    method: "POST",
    authToken,
    body: JSON.stringify({ body }),
  });
}

export function getNotifications(authToken: string) {
  return apiRequest<NotificationResponse[]>("/api/v1/notifications", {
    method: "GET",
    authToken,
  });
}

export function getUnreadNotificationCount(authToken: string) {
  return apiRequest<NotificationUnreadCountResponse>("/api/v1/notifications/unread-count", {
    method: "GET",
    authToken,
  });
}

export function markNotificationRead(notificationId: string, authToken: string) {
  return apiRequest<NotificationResponse>(`/api/v1/notifications/${notificationId}/read`, {
    method: "POST",
    authToken,
  });
}

export interface MatchConfirmationBase {
  user_id: string;
  confirmation_type: string;
  created_at: string;
}

export interface MatchConfirmationsStatusResponse {
  match_id: string;
  match_status: string;
  lost_owner_id: string;
  found_owner_id: string;
  confirmations: MatchConfirmationBase[];
}

export function getMatchConfirmations(matchId: string, authToken: string) {
  return apiRequest<MatchConfirmationsStatusResponse>(`/api/v1/matches/${matchId}/confirmations`, {
    method: "GET",
    authToken,
  });
}

export function submitMatchConfirmation(matchId: string, confirmationType: string, authToken: string) {
  return apiRequest<MatchConfirmationsStatusResponse>(`/api/v1/matches/${matchId}/confirmations`, {
    method: "POST",
    authToken,
    body: JSON.stringify({ confirmation_type: confirmationType }),
  });
}

// ---------------------------------------------------------------------------
// Phase 09 – Image Upload
// ---------------------------------------------------------------------------

export interface ImageUploadResponse {
  id: string;
  scope: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
  url: string;
  server_redaction_applied?: boolean;
  redaction_rect_count?: number | null;
}

/** Normalized rectangle fractions in [0, 1] image space. */
export interface NormalizedRedactionRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/**
 * Upload an image for a post. Scope: 'public' or 'private' (default: private).
 * Uses multipart/form-data so no Content-Type header is set manually.
 * student_card generic public upload is forced private server-side.
 */
export function uploadPostImage(
  postId: string,
  file: File,
  scope: "public" | "private",
  authToken: string
): Promise<ImageUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  return apiUpload<ImageUploadResponse>(
    `/api/v1/posts/${postId}/images?scope=${scope}`,
    formData,
    authToken
  );
}

/**
 * Server-generated redacted public derivative for student_card only.
 * Sends source image + normalized rectangles; server burns black pixels.
 * Raw source is never public-scoped.
 */
export function uploadServerRedactedStudentCardImage(
  postId: string,
  sourceFile: File,
  rectangles: NormalizedRedactionRect[],
  authToken: string
): Promise<ImageUploadResponse> {
  const formData = new FormData();
  formData.append("file", sourceFile);
  formData.append("rectangles", JSON.stringify(rectangles));
  return apiUpload<ImageUploadResponse>(
    `/api/v1/posts/${postId}/images/server-redacted`,
    formData,
    authToken
  );
}

/**
 * Upload an image to a conversation (creates an image message).
 * Scope is always 'chat', enforced server-side.
 */
export function uploadConversationImage(
  conversationId: string,
  file: File,
  authToken: string
): Promise<ImageUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  return apiUpload<ImageUploadResponse>(
    `/api/v1/conversations/${conversationId}/images`,
    formData,
    authToken
  );
}

/**
 * Returns the backend-mediated URL for retrieving an image.
 * No raw path is exposed to the client.
 */
export function getImageUrl(imageId: string): string {
  const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
  return `${apiBase}/api/v1/images/${imageId}`;
}

export interface CapabilitiesResponse {
  text_ai_suggest: boolean;
  vision_suggest: boolean;
}

export function fetchCapabilities(authToken: string) {
  return apiRequest<CapabilitiesResponse>("/api/v1/capabilities", {
    method: "GET",
    authToken,
  });
}

// ---------------------------------------------------------------------------
// Phase 13T – Text-AI no-photo fill (single-shot suggest from free text)
// ---------------------------------------------------------------------------

export interface TextSuggestionResponse {
  ok: boolean;
  category: string;
  description: string;
  source: "ai" | "fallback" | "disabled";
  reason: string;
  latency_ms: number | null;
  /** Stage B — expanded autofill fields (all optional, nullable) */
  location_text?: string | null;
  event_time_start?: string | null;
  event_time_end?: string | null;
  assistant_hint?: string | null;
  missing_fields?: string[] | null;
}

export function suggestFromText(description: string, authToken: string) {
  return apiRequest<TextSuggestionResponse>("/api/v1/text-ai/suggest", {
    method: "POST",
    authToken,
    body: JSON.stringify({ description }),
  });
}

// ---------------------------------------------------------------------------
// Phase 13V-F – Vision suggest (image -> category/description autofill)
// ---------------------------------------------------------------------------

export interface VisionSuggestionResponse {
  ok: boolean;
  category: string;
  description: string;
  source: "ai" | "fallback" | "disabled";
  reason: string;
  latency_ms: number | null;
  /** Stage B — expanded autofill fields (all optional, nullable) */
  location_text?: string | null;
  event_time_start?: string | null;
  event_time_end?: string | null;
  assistant_hint?: string | null;
  missing_fields?: string[] | null;
}

export function suggestFromImage(file: File, authToken: string) {
  const formData = new FormData();
  formData.append("file", file);
  return apiUpload<VisionSuggestionResponse>("/api/v1/vision/suggest", formData, authToken);
}
