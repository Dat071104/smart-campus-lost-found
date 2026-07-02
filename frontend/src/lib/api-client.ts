export interface ApiErrorPayload {
  error_code: string;
  message_key: string;
  details?: unknown;
}

interface ApiRequestOptions extends RequestInit {
  authToken?: string | null;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");

export async function apiRequest<T>(path: string, init?: ApiRequestOptions): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.authToken ? { Authorization: `Bearer ${init.authToken}` } : {}),
      ...(init?.headers ?? {})
    }
  });

  if (!response.ok) {
    const payload = (await response.json()) as ApiErrorPayload;
    throw payload;
  }

  return (await response.json()) as T;
}

/**
 * Upload a file using multipart/form-data (no Content-Type header set –
 * browser adds it automatically with the correct boundary).
 */
export async function apiUpload<T>(path: string, formData: FormData, authToken: string): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${authToken}`,
    },
    body: formData,
  });

  if (!response.ok) {
    const payload = (await response.json()) as ApiErrorPayload;
    throw payload;
  }

  return (await response.json()) as T;
}

