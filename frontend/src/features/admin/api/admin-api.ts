import { apiRequest } from "../../../lib/api-client";
import type { PostCategory, PostType } from "../../posts/api/posts-api";

export type AdminReportStatus = "open" | "reviewed" | "dismissed" | "actioned";

export interface AdminReportPostSummary {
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

export interface AdminReportQueueItem {
  id: string;
  reporter_user_id: string;
  post_id: string;
  reason_key: string;
  status: AdminReportStatus;
  created_at: string;
  updated_at: string;
  can_hide: boolean;
  can_restore: boolean;
  can_dismiss: boolean;
  post: AdminReportPostSummary;
}

export interface AdminReportActionResponse {
  action: "hide" | "restore" | "dismiss";
  report: AdminReportQueueItem;
}

export function fetchAdminReports(authToken: string, reportStatus: AdminReportStatus = "open") {
  return apiRequest<AdminReportQueueItem[]>(`/api/v1/admin/reports?status=${reportStatus}`, {
    method: "GET",
    authToken,
  });
}

export function hideReportedPost(reportId: string, authToken: string) {
  return apiRequest<AdminReportActionResponse>(`/api/v1/admin/reports/${reportId}/hide`, {
    method: "POST",
    authToken,
  });
}

export function restoreReportedPost(reportId: string, authToken: string) {
  return apiRequest<AdminReportActionResponse>(`/api/v1/admin/reports/${reportId}/restore`, {
    method: "POST",
    authToken,
  });
}

export function dismissAdminReport(reportId: string, authToken: string) {
  return apiRequest<AdminReportActionResponse>(`/api/v1/admin/reports/${reportId}/dismiss`, {
    method: "POST",
    authToken,
  });
}
