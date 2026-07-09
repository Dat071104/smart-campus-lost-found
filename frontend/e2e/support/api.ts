import type { APIRequestContext } from "@playwright/test";

/**
 * Direct backend API helpers for deterministic E2E setup (Phase 12C).
 * Backend runs on 127.0.0.1:8000 regardless of the frontend proxy target,
 * so specs call it directly to seed state without depending on UI timing.
 */
export const API_BASE_URL = "http://localhost:8000";

export interface RegisteredUser {
  email: string;
  password: string;
  token: string;
  userId: string;
}

export async function registerAndLogin(
  request: APIRequestContext,
  email: string,
  password = "Password123!",
  locale: "vi" | "en" = "en"
): Promise<RegisteredUser> {
  await request.post(`${API_BASE_URL}/api/v1/auth/register`, {
    data: { email, password, locale }
  });
  const loginResponse = await request.post(`${API_BASE_URL}/api/v1/auth/login`, {
    data: { email, password }
  });
  if (!loginResponse.ok()) {
    throw new Error(`Login failed for ${email}: ${loginResponse.status()} ${await loginResponse.text()}`);
  }
  const body = await loginResponse.json();
  return { email, password, token: body.access_token as string, userId: body.user.id as string };
}

export interface PublishedPost {
  id: string;
  title_public: string;
  post_type: "lost" | "found";
}

export async function createAndPublishPost(
  request: APIRequestContext,
  token: string,
  overrides: Partial<{
    post_type: "lost" | "found";
    category: string;
    description: string;
    location_text: string;
    private_identifying_info: string;
  }> = {}
): Promise<PublishedPost> {
  const payload = {
    post_type: overrides.post_type ?? "lost",
    category: overrides.category ?? "wallet",
    description: overrides.description ?? "E2E fake synthetic wallet description.",
    location_text: overrides.location_text ?? "E2E Library 1st floor",
    private_identifying_info: overrides.private_identifying_info ?? "E2E fake private note 0900000000",
  };

  const draftResponse = await request.post(`${API_BASE_URL}/api/v1/posts/drafts`, {
    headers: { Authorization: `Bearer ${token}` },
    data: payload
  });
  if (!draftResponse.ok()) {
    throw new Error(`Create draft failed: ${draftResponse.status()} ${await draftResponse.text()}`);
  }
  const draft = await draftResponse.json();

  const previewResponse = await request.post(
    `${API_BASE_URL}/api/v1/posts/drafts/${draft.id}/preview`,
    { headers: { Authorization: `Bearer ${token}` } }
  );
  if (!previewResponse.ok()) {
    throw new Error(`Preview failed: ${previewResponse.status()} ${await previewResponse.text()}`);
  }
  const preview = await previewResponse.json();

  const publishResponse = await request.post(
    `${API_BASE_URL}/api/v1/posts/drafts/${draft.id}/publish`,
    {
      headers: { Authorization: `Bearer ${token}` },
      data: { confirm: true, preview_token: preview.preview_token }
    }
  );
  if (!publishResponse.ok()) {
    throw new Error(`Publish failed: ${publishResponse.status()} ${await publishResponse.text()}`);
  }
  const published = await publishResponse.json();
  return { id: published.id, title_public: published.title_public, post_type: published.post_type };
}

export async function reportPostViaApi(
  request: APIRequestContext,
  token: string,
  postId: string,
  reasonKey = "spam"
) {
  const response = await request.post(`${API_BASE_URL}/api/v1/posts/${postId}/reports`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { reason_key: reasonKey }
  });
  if (!response.ok()) {
    throw new Error(`Report failed: ${response.status()} ${await response.text()}`);
  }
  return response.json();
}

export const E2E_ADMIN_EMAIL = "e2e-admin@example.edu";
export const E2E_ADMIN_PASSWORD = "Password123!";

/**
 * Fixed deterministic access code seeded by e2e_seed.py.
 * Not a real secret — only used in the E2E test DB to pass the governance gate.
 */
export const E2E_ACCESS_CODE = "E2E-LIVE-ACCESS";

/**
 * Redeem the E2E access code for a given user so AI routes pass governance.
 * Safe to call multiple times — the backend enforces one redemption per user
 * per code, so a duplicate call returns `{ ok: false, reason: "invalid_or_expired_code" }`
 * which is harmless.
 */
export async function redeemAccessCode(
  request: APIRequestContext,
  token: string
): Promise<void> {
  const response = await request.post(`${API_BASE_URL}/api/v1/access-codes/redeem`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { code: E2E_ACCESS_CODE },
  });
  // Silently accept both "redeemed" and "already redeemed" outcomes.
  if (!response.ok()) {
    throw new Error(
      `Access code redeem failed: ${response.status()} ${await response.text()}`
    );
  }
}
