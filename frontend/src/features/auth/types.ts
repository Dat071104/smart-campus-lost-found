export type UserRole = "user" | "admin";
export type LocaleCode = "vi" | "en";

export interface AuthUser {
  id: string;
  email: string;
  role: UserRole;
  locale: LocaleCode;
  created_at: string;
  updated_at: string;
}

export interface AuthSession {
  access_token: string;
  token_type: string;
  user: AuthUser;
}
