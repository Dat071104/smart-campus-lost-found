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
