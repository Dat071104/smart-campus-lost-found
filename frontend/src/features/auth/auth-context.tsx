import {
  PropsWithChildren,
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiErrorPayload } from "../../lib/api-client";
import { setLocale } from "../../i18n";
import { getCurrentUser, loginUser, registerUser, updateMyLocale } from "./api/auth-api";
import { clearStoredToken, readStoredToken, writeStoredToken } from "./storage";
import type { AuthSession, AuthUser, LocaleCode } from "./types";

interface AuthContextValue {
  currentUser: AuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  token: string | null;
  login: (payload: { email: string; password: string }) => Promise<AuthSession>;
  register: (payload: { email: string; password: string; locale: LocaleCode }) => Promise<AuthSession>;
  logout: () => void;
  changeLocale: (locale: LocaleCode) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: PropsWithChildren) {
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string | null>(() => readStoredToken());

  const meQuery = useQuery({
    queryKey: ["auth", "me", token],
    queryFn: () => getCurrentUser(token!),
    enabled: Boolean(token),
    retry: false
  });

  useEffect(() => {
    if (token && meQuery.isError) {
      clearStoredToken();
      setToken(null);
    }
  }, [meQuery.isError, token]);

  useEffect(() => {
    if (meQuery.data?.locale) {
      void setLocale(meQuery.data.locale);
    }
  }, [meQuery.data?.locale]);

  const persistSession = async (session: AuthSession) => {
    writeStoredToken(session.access_token);
    setToken(session.access_token);
    queryClient.setQueryData(["auth", "me", session.access_token], session.user);
    await setLocale(session.user.locale);
    return session;
  };

  const value = useMemo<AuthContextValue>(
    () => ({
      currentUser: meQuery.data ?? null,
      isAuthenticated: Boolean(token && meQuery.data),
      isLoading: Boolean(token) && meQuery.isLoading,
      token,
      login: async ({ email, password }) => persistSession(await loginUser({ email, password })),
      register: async ({ email, password, locale }) =>
        persistSession(await registerUser({ email, password, locale })),
      logout: () => {
        clearStoredToken();
        setToken(null);
        queryClient.removeQueries({ queryKey: ["auth", "me"] });
      },
      changeLocale: async (locale) => {
        if (!token) {
          await setLocale(locale);
          return;
        }

        const updatedUser = await updateMyLocale(token, locale);
        queryClient.setQueryData(["auth", "me", token], updatedUser);
        await setLocale(updatedUser.locale);
      }
    }),
    [meQuery.data, meQuery.isLoading, queryClient, token],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error("useAuth must be used within AuthProvider");
  }

  return context;
}

export function getAuthMessageKey(error: unknown, fallback: string) {
  const payload = error as ApiErrorPayload | undefined;
  return payload?.message_key ?? fallback;
}
