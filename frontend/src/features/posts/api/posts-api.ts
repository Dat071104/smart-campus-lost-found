import { apiRequest } from "../../../lib/api-client";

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
