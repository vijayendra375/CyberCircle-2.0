"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { api, setCsrfToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { consumeIntentionalSignOut, markIntentionalSignOut } from "@/lib/session";
import type { AuthResponse, LoginInput, RegisterInput, User } from "@/lib/types";

interface AuthContextValue {
  user: User | null;
  /** True until the initial session probe (/auth/me) has finished. */
  loading: boolean;
  login: (input: LoginInput) => Promise<User>;
  register: (input: RegisterInput) => Promise<User>;
  logout: () => Promise<void>;
  /** Clears local auth state after the server revoked the session (privacy deletion). */
  clearSession: () => void;
  /** Applies a user object returned by a profile update (name / language). */
  updateUser: (user: User) => void;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const { setLanguage } = useI18n();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const applyAuth = useCallback(
    (auth: AuthResponse) => {
      // A fresh session supersedes any leftover sign-out intent flag.
      consumeIntentionalSignOut();
      // CSRF token lives in memory only and is attached to unsafe requests.
      setCsrfToken(auth.csrf_token);
      setUser(auth.user);
      setLanguage(auth.user.preferred_language);
    },
    [setLanguage],
  );

  const refreshSession = useCallback(async () => {
    try {
      const me = await api.auth.me();
      if (mounted.current) {
        applyAuth(me);
      }
    } catch {
      // 401 simply means "not signed in"; network errors leave the user signed out too.
      if (mounted.current) {
        setCsrfToken(null);
        setUser(null);
      }
    } finally {
      if (mounted.current) setLoading(false);
    }
  }, [applyAuth]);

  useEffect(() => {
    // Probe the existing session once on start-up. State is only touched in
    // the asynchronous callbacks (never synchronously inside the effect).
    let cancelled = false;
    api.auth
      .me()
      .then((me) => {
        if (!cancelled) applyAuth(me);
      })
      .catch(() => {
        if (!cancelled) {
          setCsrfToken(null);
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [applyAuth]);

  const login = useCallback(
    async (input: LoginInput) => {
      const auth = await api.auth.login(input);
      applyAuth(auth);
      return auth.user;
    },
    [applyAuth],
  );

  const register = useCallback(
    async (input: RegisterInput) => {
      const auth = await api.auth.register(input);
      applyAuth(auth);
      return auth.user;
    },
    [applyAuth],
  );

  const logout = useCallback(async () => {
    markIntentionalSignOut();
    try {
      await api.auth.logout();
    } catch {
      // Even if the server call fails we still clear the local session state.
    } finally {
      setCsrfToken(null);
      setUser(null);
    }
  }, []);

  const clearSession = useCallback(() => {
    markIntentionalSignOut();
    setCsrfToken(null);
    setUser(null);
  }, []);

  const updateUser = useCallback(
    (next: User) => {
      setUser(next);
      setLanguage(next.preferred_language);
    },
    [setLanguage],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      login,
      register,
      logout,
      clearSession,
      updateUser,
      refreshSession,
    }),
    [user, loading, login, register, logout, clearSession, updateUser, refreshSession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside <AuthProvider>.");
  }
  return context;
}
