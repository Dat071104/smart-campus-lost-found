import { apiRequest } from "../../../lib/api-client";

export interface HealthResponse {
  status: string;
  service: string;
}

export function getHealth() {
  return apiRequest<HealthResponse>("/health");
}
