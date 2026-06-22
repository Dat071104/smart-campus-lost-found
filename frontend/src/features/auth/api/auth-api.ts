import { apiRequest } from "../../../lib/api-client";
import type { AuthSession, AuthUser, LocaleCode } from "../types";

interface AuthPayload {
  email: string;
  password: string;
}

export function registerUser(payload: AuthPayload & { locale: LocaleCode }) {
  return apiRequest<AuthSession>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function loginUser(payload: AuthPayload) {
  return apiRequest<AuthSession>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function getCurrentUser(authToken: string) {
  return apiRequest<AuthUser>("/api/v1/auth/me", {
    authToken
  });
}

export function updateMyLocale(authToken: string, locale: LocaleCode) {
  return apiRequest<AuthUser>("/api/v1/auth/me/locale", {
    method: "PATCH",
    authToken,
    body: JSON.stringify({ locale })
  });
}

export function getAdminHealth(authToken: string) {
  return apiRequest<{ status: string; scope: string }>("/api/v1/admin/health", {
    authToken
  });
}
