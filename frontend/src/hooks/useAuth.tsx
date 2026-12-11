import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from "react";
import { disablePush } from "@/hooks/usePush";
import { AUTH_EXPIRED_EVENT, authApi } from "@/services/api";
import type { User } from "@/types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  setup: (email: string, password: string, token: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["auth", "me"],
    queryFn: async () => {
      try {
        return (await authApi.me()).user;
      } catch {
        return null;
      }
    },
    staleTime: 5 * 60_000,
    retry: false,
  });

  const setUser = useCallback((user: User | null) => qc.setQueryData(["auth", "me"], user), [qc]);

  useEffect(() => {
    const onExpired = () => {
      if (qc.getQueryData(["auth", "me"])) {
        qc.clear();
        setUser(null);
      }
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired);
  }, [qc, setUser]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: data ?? null,
      loading: isLoading,
      login: async (email, password) => {
        setUser((await authApi.login(email, password)).user);
      },
      setup: async (email, password, token) => {
        setUser((await authApi.setup(email, password, token)).user);
      },
      logout: async () => {
        try {
          await disablePush().catch(() => undefined);
          await authApi.logout();
        } finally {
          qc.clear();
          setUser(null);
        }
      },
      refresh: async () => {
        await qc.invalidateQueries({ queryKey: ["auth", "me"] });
      },
    }),
    [data, isLoading, qc, setUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
